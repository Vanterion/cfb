#!/usr/bin/env python3

import socket
import random
import sys

def send_vse(target_ip, target_port=27015, spoof_ip=None):
    if spoof_ip is None:
        spoof_ip = f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}"
    
    # VSE A2S_INFO Query payload 
    # \xff\xff\xff\xff = 0xFFFFFFFF (connectionless packet)
    # TS = Source Engine Query
    payload = b'\xff\xff\xff\xff\x54\x53\x6f\x75\x72\x63\x65\x20\x45\x6e\x67\x69\x6e\x65\x20\x51\x75\x65\x72\x79\x00'
    
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(3)
        s.sendto(payload, (target_ip, target_port))
        data, addr = s.recvfrom(4096)
        s.close()
        return True, len(data)
    except socket.timeout:
        return False, 0
    except Exception as e:
        return False, 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 vse_single.py <target_ip> [port]")
        sys.exit(1)
    
    target = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 27015
    
    success, size = send_vse(target, port)
    if success:
        print(f"[+] VSE query sent to {target}:{port}, response size: {size} bytes")
    else:
        print("[-] No response (server may not be VSE or offline)")