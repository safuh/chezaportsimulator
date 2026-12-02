#!/bin/bash
# multi_identity_camoufox.sh
# Simulates multiple concurrent Camoufox identities with per-instance MAC + IP.
# Run as root on Kali Linux.

set -euo pipefail

# ===================== CONFIGURATION =====================
NUM_INSTANCES=3
BASE_SUBNET="192.168.1"          # Must match your physical LAN subnet
GATEWAY="192.168.1.1"            # Your router's IP
DNS="8.8.8.8"
PHYSICAL_IFACE="eth0"            # Change to wlan0 if using Wi‑Fi
CAMOUFOX_BIN="camoufox-cli"      # Or use the Python API via a wrapper
TARGET_URL="https://chezaport-web.onrender.com"
# =========================================================

# Verify root
if [[ $EUID -ne 0 ]]; then
   echo "This script must be run as root."
   exit 1
fi

# Ensure macchanger and iproute2 are installed
if ! command -v ip &>/dev/null || ! command -v macchanger &>/dev/null; then
    echo "Installing required packages..."
    apt-get update && apt-get install -y iproute2 macchanger
fi

# Function to generate a random locally administered unicast MAC address
generate_mac() {
    # First octet: locally administered (0x02) + unicast (0x00) => 0x02, 0x06, 0x0A, 0x0E
    local first_octet=$(( (RANDOM % 4) * 4 + 2 ))
    printf "%02x:%02x:%02x:%02x:%02x:%02x" \
        "$first_octet" "$((RANDOM % 256))" "$((RANDOM % 256))" \
        "$((RANDOM % 256))" "$((RANDOM % 256))" "$((RANDOM % 256))"
}

# Array to store namespace names
NAMESPACES=()

cleanup() {
    echo "[*] Cleaning up namespaces..."
    for ns in "${NAMESPACES[@]}"; do
        ip netns del "$ns" 2>/dev/null || true
    done
}
trap cleanup EXIT

# ===================== MAIN LOOP =====================
for i in $(seq 1 "$NUM_INSTANCES"); do
    NS_NAME="camoufox_ns_${i}"
    MAC_ADDR=$(generate_mac)
    IP_ADDR="${BASE_SUBNET}.$((100 + i))"   # e.g., .101, .102, .103
    VETH_NAME="macvlan${i}"

    echo "[*] Creating namespace ${NS_NAME} with MAC ${MAC_ADDR} and IP ${IP_ADDR}"

    # 1. Create network namespace
    ip netns add "$NS_NAME"
    NAMESPACES+=("$NS_NAME")

    # 2. Create a macvlan interface on the physical NIC with the custom MAC
    ip link add link "$PHYSICAL_IFACE" \
        name "$VETH_NAME" \
        address "$MAC_ADDR" \
        type macvlan mode bridge

    # 3. Move the macvlan interface into the namespace
    ip link set "$VETH_NAME" netns "$NS_NAME"

    # 4. Configure the interface inside the namespace
    ip netns exec "$NS_NAME" ip link set lo up
    ip netns exec "$NS_NAME" ip link set "$VETH_NAME" up
    ip netns exec "$NS_NAME" ip addr add "${IP_ADDR}/24" dev "$VETH_NAME"
    ip netns exec "$NS_NAME" ip route add default via "$GATEWAY" dev "$VETH_NAME"
    echo "nameserver $DNS" > "/etc/netns/${NS_NAME}/resolv.conf" 2>/dev/null || {
        mkdir -p "/etc/netns/${NS_NAME}"
        echo "nameserver $DNS" > "/etc/netns/${NS_NAME}/resolv.conf"
    }

    # 5. Launch Camoufox inside the namespace with a unique fingerprint
    #    Using a unique persistent profile per instance forces a distinct fingerprint.
    PROFILE_DIR="/root/.camoufox-profiles/identity_${i}"
    mkdir -p "$PROFILE_DIR"

    # The 'ip netns exec' ensures the browser binds to the namespace's IP.
    # '--persistent' freezes a unique fingerprint for this profile.
    ip netns exec "$NS_NAME" \
        "$CAMOUFOX_BIN" \
        --persistent "$PROFILE_DIR" \
        open "$TARGET_URL" &

    echo "[+] Launched Camoufox instance ${i} (PID $!) in ${NS_NAME}"
done

echo "[*] All ${NUM_INSTANCES} instances launched. Press Ctrl+C to tear down namespaces."
wait