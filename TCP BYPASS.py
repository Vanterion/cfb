#!/usr/bin/env python3

import socket
import random
import struct
import time
import threading
import hashlib
import os
import sys
import argparse
import binascii

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.backends import default_backend
except ImportError:
    print("[!] ติดตั้ง cryptography: pip install cryptography")
    sys.exit(1)

class TCPBypassPro:
    def __init__(self, target, port, mode='syn_evasion', encrypt=True, key=None, obfuscate=True):
        self.target = target
        self.port = port
        self.mode = mode
        self.encrypt = encrypt
        self.key = key or self.generate_key()
        self.obfuscate = obfuscate
        self.seq = random.randint(0, 0xffffffff)
        self.ack = 0
        self.window = 65535
        self.mss = 1460
        self.ip_id = random.randint(0, 65535)

    def generate_key(self):
        return hashlib.sha256(os.urandom(32)).digest()[:16]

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

    def build_ip_header(self, src_ip, dst_ip, proto, length, flags=0):
        return struct.pack('!BBHHHBBH4s4s',
            0x45, 0, length, self.ip_id, flags, 0, 64, proto,
            socket.inet_aton(src_ip), socket.inet_aton(dst_ip))

    def build_tcp_header(self, src_port, dst_port, seq, ack, flags, window, options=b''):
        offset = (5 + len(options)//4) << 4
        tcp_header = struct.pack('!HHLLBBHHH',
            src_port, dst_port, seq, ack,
            offset, flags, window, 0, 0)
        if options:
            tcp_header += options
        return tcp_header

    def build_tcp_options(self, mode):
        options = b''
        if mode == 'syn_evasion':
            options += b'\x02\x04\x05\xb4'  # MSS 1460
            options += b'\x01'              # NOP
            options += b'\x01'              # NOP
            options += b'\x03\x03\x06'      # WS 6
            options += b'\x01'              # NOP
            options += b'\x01'              # NOP
            options += b'\x04\x02'          # SACK Permitted
            options += b'\x01'              # NOP
            options += b'\x01'              # NOP
            options += b'\x08\x0a' + struct.pack('!II', int(time.time()), int(time.time()))  # Timestamp
        elif mode == 'split_handshake':
            options += b'\x02\x04\x05\xb4'
            options += b'\x01\x03\x03\x07'
        elif mode == 'overlap':
            options += b'\x02\x04\x05\xb4'
            options += b'\x01\x01\x04\x02'
        else:
            options += b'\x02\x04\x05\xb4'
        return options

    def send_packet(self, src_ip, src_port, dst_ip, dst_port, seq, ack, flags, payload=b'', options_mode=None):
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
        tcp_options = self.build_tcp_options(options_mode or self.mode)
        tcp_header = self.build_tcp_header(src_port, dst_port, seq, ack, flags, self.window, tcp_options)
        pseudo_header = struct.pack('!4s4sBBH',
            socket.inet_aton(src_ip), socket.inet_aton(dst_ip),
            0, socket.IPPROTO_TCP, len(tcp_header) + len(payload))
        tcp_checksum = self.checksum(pseudo_header + tcp_header + payload)
        tcp_header = struct.pack('!HHLLBBHHH',
            src_port, dst_port, seq, ack,
            (5 + len(tcp_options)//4) << 4, flags, self.window, 0, tcp_checksum) + tcp_options
        ip_header = self.build_ip_header(src_ip, dst_ip, socket.IPPROTO_TCP, len(tcp_header) + len(payload))
        packet = ip_header + tcp_header + payload
        s.sendto(packet, (dst_ip, 0))
        s.close()
        return True

    def syn_evasion(self, payload):
        src_ip = self.random_ip()
        src_port = self.random_port()
        seq = self.seq
        self.seq += 1
        return self.send_packet(src_ip, src_port, self.target, self.port, seq, 0, 0x02, payload, 'syn_evasion')

    def split_handshake(self, payload):
        src_ip = self.random_ip()
        src_port = self.random_port()
        seq = self.seq
        self.seq += 1
        self.send_packet(src_ip, src_port, self.target, self.port, seq, 0, 0x02, b'', 'split_handshake')
        time.sleep(random.uniform(0.1, 0.3))
        self.send_packet(src_ip, src_port, self.target, self.port, seq + 1, 0, 0x10, payload[:len(payload)//2])
        time.sleep(random.uniform(0.1, 0.3))
        return self.send_packet(src_ip, src_port, self.target, self.port, seq + 1 + len(payload)//2, 0, 0x10, payload[len(payload)//2:])

    def overlap(self, payload):
        src_ip = self.random_ip()
        src_port = self.random_port()
        seq = self.seq
        self.seq += len(payload)
        self.send_packet(src_ip, src_port, self.target, self.port, seq, 0, 0x02, payload[:20], 'overlap')
        time.sleep(random.uniform(0.05, 0.15))
        return self.send_packet(src_ip, src_port, self.target, self.port, seq + 10, 0, 0x10, payload, 'overlap')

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

    def xor_obfuscate(self, data):
        key = hashlib.md5(str(random.randint(0, 0xffffffff)).encode()).digest()
        return bytes([data[i] ^ key[i % len(key)] for i in range(len(data))])

    def xor_deobfuscate(self, data):
        key = hashlib.md5(str(random.randint(0, 0xffffffff)).encode()).digest()
        return bytes([data[i] ^ key[i % len(key)] for i in range(len(data))])

    def send(self, message):
        payload = message.encode() if isinstance(message, str) else message
        if self.obfuscate:
            payload = self.xor_obfuscate(payload)
        if self.encrypt:
            payload = self.encrypt_aes(payload)
        print(f"[*] Mode: {self.mode.upper()}")
        print(f"[*] Encryption: {self.encrypt}")
        print(f"[*] Obfuscation: {self.obfuscate}")
        print(f"[*] SEQ: {hex(self.seq)}")
        print(f"[*] Sending {len(payload)} bytes...")
        if self.mode == 'syn_evasion':
            return self.syn_evasion(payload)
        elif self.mode == 'split_handshake':
            return self.split_handshake(payload)
        elif self.mode == 'overlap':
            return self.overlap(payload)
        else:
            return self.syn_evasion(payload)

class TCPBypassClient:
    def __init__(self, server_ip, server_port, key=None, mode='syn_evasion'):
        self.server_ip = server_ip
        self.server_port = server_port
        self.key = key or hashlib.sha256(b'default_key').digest()[:16]
        self.mode = mode

    def send_message(self, message):
        bypass = TCPBypassPro(
            target=self.server_ip,
            port=self.server_port,
            mode=self.mode,
            encrypt=True,
            key=self.key,
            obfuscate=True
        )
        return bypass.send(message)

class TCPTunnel:
    def __init__(self, listen_port, remote_ip, remote_port, mode='syn_evasion'):
        self.listen_port = listen_port
        self.remote_ip = remote_ip
        self.remote_port = remote_port
        self.mode = mode
        self.running = True

    def tunnel_tcp_to_tcp(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('0.0.0.0', self.listen_port))
        server.listen(5)
        print(f"[*] TCP Tunnel listening on port {self.listen_port}")
        print(f"[*] Forwarding to {self.remote_ip}:{self.remote_port} via {self.mode}")
        while self.running:
            try:
                client, addr = server.accept()
                data = client.recv(65535)
                print(f"[*] Received {len(data)} bytes from {addr}")
                bypass = TCPBypassPro(
                    target=self.remote_ip,
                    port=self.remote_port,
                    mode=self.mode,
                    encrypt=True,
                    obfuscate=True
                )
                bypass.send(data)
                client.close()
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"[!] Error: {e}")

def main():
    parser = argparse.ArgumentParser(description='TCP Bypass Pro 2026')
    parser.add_argument('-t', '--target', help='Target IP')
    parser.add_argument('-p', '--port', type=int, default=80, help='Target port')
    parser.add_argument('-m', '--mode', default='syn_evasion', choices=['syn_evasion', 'split_handshake', 'overlap'],
                        help='Bypass mode: syn_evasion|split_handshake|overlap')
    parser.add_argument('-k', '--key', help='Encryption key (16 bytes)')
    parser.add_argument('--no-encrypt', action='store_true', help='Disable encryption')
    parser.add_argument('--no-obfuscate', action='store_true', help='Disable obfuscation')
    parser.add_argument('--message', help='Message to send')
    parser.add_argument('--tunnel', action='store_true', help='Start TCP tunnel mode')
    parser.add_argument('--listen-port', type=int, default=9999, help='Tunnel listen port')
    args = parser.parse_args()

    if args.tunnel:
        tunnel = TCPTunnel(args.listen_port, args.target, args.port, args.mode)
        tunnel.tunnel_tcp_to_tcp()
        return

    if not args.target:
        print("[!] ต้องระบุ --target")
        return

    key = args.key.encode() if args.key else None
    bypass = TCPBypassPro(
        target=args.target,
        port=args.port,
        mode=args.mode,
        encrypt=not args.no_encrypt,
        key=key,
        obfuscate=not args.no_obfuscate
    )

    message = args.message or "Hello from TCP Bypass Pro 2026!"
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