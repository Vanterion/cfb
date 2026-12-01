#!/usr/bin/env python3

import socket
import random
import struct
import sys

def send_ack(target_ip, target_port, src_ip=None, src_port=None):
    if src_ip is None:
        src_ip = f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}"
    if src_port is None:
        src_port = random.randint(1024, 65535)

    seq = random.randint(0, 0xffffffff)
    ack = random.randint(0, 0xffffffff)
    window = 65535

    def checksum(data):
        if len(data) % 2 != 0:
            data += b'\x00'
        s = sum(struct.unpack('!%dH' % (len(data)//2), data))
        s = (s >> 16) + (s & 0xffff)
        s += s >> 16
        return ~s & 0xffff

    ip_header = struct.pack('!BBHHHBBH4s4s',
        0x45, 0, 40, 0, 0, 0, 64, socket.IPPROTO_TCP,
        socket.inet_aton(src_ip), socket.inet_aton(target_ip))

    tcp_header = struct.pack('!HHLLBBHHH',
        src_port, target_port, seq, ack,
        0x50, 0x10, window, 0, 0)

    pseudo_header = struct.pack('!4s4sBBH',
        socket.inet_aton(src_ip), socket.inet_aton(target_ip),
        0, socket.IPPROTO_TCP, len(tcp_header))

    tcp_checksum = checksum(pseudo_header + tcp_header)
    tcp_header = struct.pack('!HHLLBBHHH',
        src_port, target_port, seq, ack,
        0x50, 0x10, window, 0, tcp_checksum)

    packet = ip_header + tcp_header

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
        s.sendto(packet, (target_ip, 0))
        s.close()
        return True
    except PermissionError:
        print("[!] ต้องใช้ root/sudo เพื่อใช้ raw socket")
        return False
    except Exception as e:
        print(f"[!] Error: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python3 ack_single.py <target_ip> <target_port> [src_ip] [src_port]")
        sys.exit(1)

    target_ip = sys.argv[1]
    target_port = int(sys.argv[2])
    src_ip = sys.argv[3] if len(sys.argv) > 3 else None
    src_port = int(sys.argv[4]) if len(sys.argv) > 4 else None

    success = send_ack(target_ip, target_port, src_ip, src_port)
    if success:
        print(f"[+] ACK sent to {target_ip}:{target_port} from {src_ip or 'random'}:{src_port or 'random'}")