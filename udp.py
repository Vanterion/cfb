#!/usr/bin/env python3

import socket
import random
import struct
import time
import threading
import hashlib
import base64
import os
import sys
import argparse
import binascii
from concurrent.futures import ThreadPoolExecutor

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.backends import default_backend
except ImportError:
    print("[!] ติดตั้ง cryptography: pip install cryptography")
    sys.exit(1)

class UDPBypassPro:
    def __init__(self, target, port, mode='faketcp', encrypt=True, key=None, obfuscate=True):
        self.target = target
        self.port = port
        self.mode = mode
        self.encrypt = encrypt
        self.key = key or self.generate_key()
        self.obfuscate = obfuscate
        self.session_id = random.randint(0, 0xffffffff)
        self.seq = random.randint(0, 0xffffffff)
        self.ack = random.randint(0, 0xffffffff)
        self.payload = None

    def generate_key(self):
        return hashlib.sha256(os.urandom(32)).digest()[:16]

    def xor_obfuscate(self, data):
        key = hashlib.md5(str(self.session_id).encode()).digest()
        return bytes([data[i] ^ key[i % len(key)] for i in range(len(data))])

    def xor_deobfuscate(self, data):
        key = hashlib.md5(str(self.session_id).encode()).digest()
        return bytes([data[i] ^ key[i % len(key)] for i in range(len(data))])

    def encrypt_aes(self, data):
        if not self.encrypt:
            return data
        iv = os.urandom(16)
        cipher = Cipher(algorithms.AES(self.key), modes.CFB(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        return iv + encryptor.update(data) + encryptor.finalize()

    def decrypt_aes(self, data):
        if not self.encrypt:
            return data
        iv = data[:16]
        cipher = Cipher(algorithms.AES(self.key), modes.CFB(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        return decryptor.update(data[16:]) + decryptor.finalize()

    def checksum(self, data):
        if len(data) % 2 != 0:
            data += b'\x00'
        s = sum(struct.unpack('!%dH' % (len(data)//2), data))
        s = (s >> 16) + (s & 0xffff)
        s += s >> 16
        return ~s & 0xffff

    def random_ip(self):
        return socket.inet_ntoa(struct.pack('!I', random.randint(0x01000000, 0xfe000000)))

    def random_port(self):
        return random.randint(1024, 65535)

    def build_tcp_header(self, src_ip, dst_ip, src_port, dst_port, seq, ack, flags=0x02, window=8192):
        tcp_header = struct.pack('!HHLLBBHHH',
            src_port, dst_port, seq, ack,
            0x50, flags, window, 0, 0)
        pseudo_header = struct.pack('!4s4sBBH',
            socket.inet_aton(src_ip), socket.inet_aton(dst_ip),
            0, socket.IPPROTO_TCP, len(tcp_header))
        tcp_checksum = self.checksum(pseudo_header + tcp_header)
        return struct.pack('!HHLLBBHHH',
            src_port, dst_port, seq, ack,
            0x50, flags, window, 0, tcp_checksum)

    def build_icmp_header(self, type=8, code=0, ident=None, seq=None):
        ident = ident or random.randint(0, 65535)
        seq = seq or random.randint(0, 65535)
        icmp_header = struct.pack('!BBHHH', type, code, 0, ident, seq)
        icmp_checksum = self.checksum(icmp_header)
        return struct.pack('!BBHHH', type, code, icmp_checksum, ident, seq)

    def send_faketcp(self, payload):
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
        src_ip = self.random_ip()
        src_port = self.random_port()
        seq = self.seq
        self.seq += len(payload)
        tcp_header = self.build_tcp_header(src_ip, self.target, src_port, self.port, seq, self.ack)
        ip_header = struct.pack('!BBHHHBBH4s4s',
            0x45, 0, 20 + len(tcp_header) + len(payload),
            0, 0, 0, 64, socket.IPPROTO_TCP,
            socket.inet_aton(src_ip), socket.inet_aton(self.target))
        packet = ip_header + tcp_header + payload
        s.sendto(packet, (self.target, 0))
        s.close()
        return True

    def send_fakeicmp(self, payload):
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
        src_ip = self.random_ip()
        icmp_header = self.build_icmp_header(8, 0)
        ip_header = struct.pack('!BBHHHBBH4s4s',
            0x45, 0, 20 + len(icmp_header) + len(payload),
            0, 0, 0, 64, 1,
            socket.inet_aton(src_ip), socket.inet_aton(self.target))
        packet = ip_header + icmp_header + payload
        s.sendto(packet, (self.target, 0))
        s.close()
        return True

    def send_rawudp(self, payload):
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
        src_ip = self.random_ip()
        src_port = self.random_port()
        ip_header = struct.pack('!BBHHHBBH4s4s',
            0x45, 0, 20 + 8 + len(payload), 0, 0, 0, 64, socket.IPPROTO_UDP,
            socket.inet_aton(src_ip), socket.inet_aton(self.target))
        udp_header = struct.pack('!HHHH', src_port, self.port, 8 + len(payload), 0)
        pseudo_header = struct.pack('!4s4sBBH',
            socket.inet_aton(src_ip), socket.inet_aton(self.target),
            0, socket.IPPROTO_UDP, 8 + len(payload))
        udp_checksum = self.checksum(pseudo_header + udp_header + payload)
        udp_header = struct.pack('!HHHH', src_port, self.port, 8 + len(payload), udp_checksum)
        packet = ip_header + udp_header + payload
        s.sendto(packet, (self.target, 0))
        s.close()
        return True

    def send_with_handshake(self, payload):
        if self.mode == 'faketcp':
            return self.send_faketcp(payload)
        elif self.mode == 'fakeicmp':
            return self.send_fakeicmp(payload)
        elif self.mode == 'raw':
            return self.send_rawudp(payload)
        else:
            return self.send_rawudp(payload)

    def send(self, message):
        payload = message.encode() if isinstance(message, str) else message
        if self.obfuscate:
            payload = self.xor_obfuscate(payload)
        if self.encrypt:
            payload = self.encrypt_aes(payload)
        print(f"[*] Mode: {self.mode.upper()}")
        print(f"[*] Encryption: {self.encrypt}")
        print(f"[*] Obfuscation: {self.obfuscate}")
        print(f"[*] Session ID: {hex(self.session_id)}")
        print(f"[*] Sending {len(payload)} bytes...")
        result = self.send_with_handshake(payload)
        return result

class UDPBypassClient:
    def __init__(self, server_ip, server_port, key=None, mode='faketcp'):
        self.server_ip = server_ip
        self.server_port = server_port
        self.key = key or hashlib.sha256(b'default_key').digest()[:16]
        self.mode = mode

    def send_message(self, message):
        bypass = UDPBypassPro(
            target=self.server_ip,
            port=self.server_port,
            mode=self.mode,
            encrypt=True,
            key=self.key,
            obfuscate=True
        )
        return bypass.send(message)

    def listen(self, port=9999):
        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_sock.bind(('0.0.0.0', port))
        print(f"[*] Listening on UDP port {port}")
        while True:
            data, addr = udp_sock.recvfrom(65535)
            print(f"[*] Received {len(data)} bytes from {addr}")
            bypass = UDPBypassPro(
                target=addr[0],
                port=addr[1],
                mode=self.mode,
                encrypt=True,
                key=self.key,
                obfuscate=True
            )
            if bypass.encrypt:
                try:
                    data = bypass.decrypt_aes(data)
                except:
                    pass
            if bypass.obfuscate:
                data = bypass.xor_deobfuscate(data)
            print(f"[+] Decrypted: {data}")

class UDPTunnel:
    def __init__(self, listen_port, remote_ip, remote_port, mode='faketcp'):
        self.listen_port = listen_port
        self.remote_ip = remote_ip
        self.remote_port = remote_port
        self.mode = mode
        self.running = True

    def tunnel_udp_to_tcp(self):
        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_sock.bind(('0.0.0.0', self.listen_port))
        print(f"[*] UDP Tunnel listening on port {self.listen_port}")
        print(f"[*] Forwarding to {self.remote_ip}:{self.remote_port} via {self.mode}")
        while self.running:
            try:
                data, addr = udp_sock.recvfrom(65535)
                print(f"[*] Forwarding {len(data)} bytes from {addr}")
                bypass = UDPBypassPro(
                    target=self.remote_ip,
                    port=self.remote_port,
                    mode=self.mode,
                    encrypt=True,
                    obfuscate=True
                )
                bypass.send(data)
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"[!] Error: {e}")

def main():
    parser = argparse.ArgumentParser(description='UDP Bypass Pro 2026')
    parser.add_argument('-t', '--target', help='Target IP')
    parser.add_argument('-p', '--port', type=int, default=80, help='Target port')
    parser.add_argument('-m', '--mode', default='faketcp', choices=['raw', 'faketcp', 'fakeicmp'],
                        help='Bypass mode: raw|faketcp|fakeicmp')
    parser.add_argument('-k', '--key', help='Encryption key (16 bytes)')
    parser.add_argument('--no-encrypt', action='store_true', help='Disable encryption')
    parser.add_argument('--no-obfuscate', action='store_true', help='Disable obfuscation')
    parser.add_argument('--tunnel', action='store_true', help='Start UDP tunnel mode')
    parser.add_argument('--listen-port', type=int, default=9999, help='Tunnel listen port')
    parser.add_argument('--message', help='Message to send')
    parser.add_argument('--server', action='store_true', help='Start server mode (listen for UDP)')
    args = parser.parse_args()

    if args.tunnel:
        tunnel = UDPTunnel(args.listen_port, args.target, args.port, args.mode)
        tunnel.tunnel_udp_to_tcp()
        return

    if args.server:
        key = args.key.encode() if args.key else None
        client = UDPBypassClient(args.target or '0.0.0.0', args.port or 9999, key, args.mode)
        client.listen(args.port or 9999)
        return

    if not args.target:
        print("[!] ต้องระบุ --target")
        return

    key = args.key.encode() if args.key else None
    bypass = UDPBypassPro(
        target=args.target,
        port=args.port,
        mode=args.mode,
        encrypt=not args.no_encrypt,
        key=key,
        obfuscate=not args.no_obfuscate
    )

    message = args.message or "Hello from UDP Bypass Pro 2026!"
    result = bypass.send(message)
    if result:
        print("[+] Packet sent successfully!")
    else:
        print("[-] Failed to send packet (need root/sudo)")

if __name__ == "__main__":
    try:
        main()
    except PermissionError:
        print("[!] ต้องใช้ root/sudo เพื่อใช้ raw socket")
        sys.exit(1)
