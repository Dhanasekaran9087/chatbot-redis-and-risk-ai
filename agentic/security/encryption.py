"""
Encryption utilities for data at rest and in transit.

Provides:
- AES-256 encryption for data at rest
- Message encryption for A2A protocol
- Key management
"""

import base64
import os
from typing import Tuple

from cryptography.fernet import Fernet
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class SymmetricEncryption:
    """Symmetric encryption using AES-256."""

    def __init__(self, key: bytes):
        """
        Initialize with an encryption key.

        Args:
            key: 32-byte encryption key for AES-256
        """
        if len(key) != 32:
            raise ValueError("Key must be 32 bytes for AES-256")
        self.key = key

    @classmethod
    def generate_key(cls) -> bytes:
        """Generate a new random encryption key."""
        return os.urandom(32)

    @classmethod
    def derive_key(cls, password: str, salt: Optional[bytes] = None) -> Tuple[bytes, bytes]:
        """
        Derive an encryption key from a password.

        Args:
            password: Password to derive key from
            salt: Salt for key derivation (generated if not provided)

        Returns:
            Tuple of (key, salt)
        """
        if salt is None:
            salt = os.urandom(16)

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend(),
        )

        key = kdf.derive(password.encode())
        return key, salt

    def encrypt(self, plaintext: bytes) -> bytes:
        """
        Encrypt data using AES-256-GCM.

        Returns:
            Encrypted data (IV + ciphertext + tag)
        """
        # Generate random IV
        iv = os.urandom(16)

        # Create cipher
        cipher = Cipher(
            algorithms.AES(self.key),
            modes.GCM(iv),
            backend=default_backend(),
        )
        encryptor = cipher.encryptor()

        # Encrypt
        ciphertext = encryptor.update(plaintext) + encryptor.finalize()

        # Return IV + ciphertext + tag
        return iv + ciphertext + encryptor.tag

    def decrypt(self, encrypted_data: bytes) -> bytes:
        """
        Decrypt data encrypted with AES-256-GCM.

        Args:
            encrypted_data: IV + ciphertext + tag
        """
        # Extract components
        iv = encrypted_data[:16]
        tag = encrypted_data[-16:]
        ciphertext = encrypted_data[16:-16]

        # Create cipher
        cipher = Cipher(
            algorithms.AES(self.key),
            modes.GCM(iv, tag),
            backend=default_backend(),
        )
        decryptor = cipher.decryptor()

        # Decrypt
        plaintext = decryptor.update(ciphertext) + decryptor.finalize()

        return plaintext

    def encrypt_string(self, plaintext: str) -> str:
        """
        Encrypt a string and return base64-encoded result.
        """
        encrypted = self.encrypt(plaintext.encode())
        return base64.b64encode(encrypted).decode()

    def decrypt_string(self, encrypted_b64: str) -> str:
        """
        Decrypt a base64-encoded encrypted string.
        """
        encrypted = base64.b64decode(encrypted_b64.encode())
        plaintext = self.decrypt(encrypted)
        return plaintext.decode()


class AsymmetricEncryption:
    """Asymmetric encryption using RSA."""

    def __init__(
        self,
        private_key: Optional[rsa.RSAPrivateKey] = None,
        public_key: Optional[rsa.RSAPublicKey] = None,
    ):
        """
        Initialize with RSA keys.

        Args:
            private_key: RSA private key (for decryption)
            public_key: RSA public key (for encryption)
        """
        self.private_key = private_key
        self.public_key = public_key

    @classmethod
    def generate_keypair(cls, key_size: int = 2048) -> "AsymmetricEncryption":
        """Generate a new RSA keypair."""
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=key_size,
            backend=default_backend(),
        )
        public_key = private_key.public_key()

        return cls(private_key=private_key, public_key=public_key)

    def encrypt(self, plaintext: bytes) -> bytes:
        """
        Encrypt data with the public key.
        """
        if not self.public_key:
            raise ValueError("Public key not available")

        ciphertext = self.public_key.encrypt(
            plaintext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

        return ciphertext

    def decrypt(self, ciphertext: bytes) -> bytes:
        """
        Decrypt data with the private key.
        """
        if not self.private_key:
            raise ValueError("Private key not available")

        plaintext = self.private_key.decrypt(
            ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

        return plaintext

    def export_private_key(self, password: Optional[str] = None) -> bytes:
        """Export private key in PEM format."""
        if not self.private_key:
            raise ValueError("Private key not available")

        encryption = serialization.NoEncryption()
        if password:
            encryption = serialization.BestAvailableEncryption(password.encode())

        pem = self.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=encryption,
        )

        return pem

    def export_public_key(self) -> bytes:
        """Export public key in PEM format."""
        if not self.public_key:
            raise ValueError("Public key not available")

        pem = self.public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

        return pem


class MessageEncryption:
    """
    End-to-end encryption for A2A messages.

    Uses hybrid encryption: RSA for key exchange, AES for message content.
    """

    def __init__(self, keypair: AsymmetricEncryption):
        self.keypair = keypair
        self._peer_keys: dict[str, rsa.RSAPublicKey] = {}

    def register_peer_key(self, peer_id: str, public_key: rsa.RSAPublicKey) -> None:
        """Register a peer's public key."""
        self._peer_keys[peer_id] = public_key

    def encrypt_message(self, recipient_id: str, message: bytes) -> dict:
        """
        Encrypt a message for a recipient.

        Returns:
            Dict with encrypted_key and encrypted_data
        """
        peer_key = self._peer_keys.get(recipient_id)
        if not peer_key:
            raise ValueError(f"No public key for recipient {recipient_id}")

        # Generate ephemeral symmetric key
        sym_key = SymmetricEncryption.generate_key()

        # Encrypt message with symmetric key
        sym_enc = SymmetricEncryption(sym_key)
        encrypted_data = sym_enc.encrypt(message)

        # Encrypt symmetric key with recipient's public key
        asym_enc = AsymmetricEncryption(public_key=peer_key)
        encrypted_key = asym_enc.encrypt(sym_key)

        return {
            "encrypted_key": base64.b64encode(encrypted_key).decode(),
            "encrypted_data": base64.b64encode(encrypted_data).decode(),
        }

    def decrypt_message(self, encrypted_message: dict) -> bytes:
        """
        Decrypt a message.

        Args:
            encrypted_message: Dict with encrypted_key and encrypted_data
        """
        if not self.keypair.private_key:
            raise ValueError("Private key not available for decryption")

        # Decrypt symmetric key
        encrypted_key = base64.b64decode(encrypted_message["encrypted_key"])
        sym_key = self.keypair.decrypt(encrypted_key)

        # Decrypt message
        encrypted_data = base64.b64decode(encrypted_message["encrypted_data"])
        sym_enc = SymmetricEncryption(sym_key)
        message = sym_enc.decrypt(encrypted_data)

        return message
