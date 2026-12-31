import base64
import binascii
import hashlib
import os
from typing import Optional

from Cryptodome import Random
from Cryptodome.Cipher import AES
from Cryptodome.Util.Padding import pad, unpad
from PIL import Image, UnidentifiedImageError


def _lsb_hide(input_filename: str, output_filename: str, message: str) -> None:
    """
    Hide a UTF-8 string in an image using sequential row-major RGB LSB encoding.

    Wire format matches ``stegano.lsb`` with the identity generator:
    ``"<char_length>:<message>"`` encoded 8 bits per byte (MSB first) into the
    least significant bit of the R, G, and B channels (alpha preserved if RGBA).
    """
    with Image.open(input_filename) as src:
        if src.mode not in ("RGB", "RGBA"):
            if src.mode in ("LA", "PA") or (
                src.mode == "P" and "transparency" in src.info
            ):
                img = src.convert("RGBA")
            else:
                img = src.convert("RGB")
        else:
            img = src.copy()

    framed = f"{len(message)}:{message}".encode("utf-8")
    total_bits = len(framed) * 8
    width, height = img.size
    capacity_bits = width * height * 3

    if total_bits > capacity_bits:
        raise ValueError(
            f"The message you want to hide is too long for this image "
            f"({total_bits} bits needed, {capacity_bits} bits available)."
        )

    pixels = img.load()
    has_alpha = img.mode == "RGBA"
    bit_index = 0
    pixel_index = 0

    while bit_index < total_bits:
        col = pixel_index % width
        row = pixel_index // width
        pixel = pixels[col, row]

        channels = [pixel[0], pixel[1], pixel[2]]
        for c in range(3):
            if bit_index < total_bits:
                byte_val = framed[bit_index >> 3]
                bit = (byte_val >> (7 - (bit_index & 7))) & 1
            else:
                bit = 0
            channels[c] = (channels[c] & ~1) | bit
            bit_index += 1

        if has_alpha:
            pixels[col, row] = (channels[0], channels[1], channels[2], pixel[3])
        else:
            pixels[col, row] = (channels[0], channels[1], channels[2])

        pixel_index += 1

    img.save(output_filename, format="PNG")


def _lsb_reveal(input_image_file: str) -> Optional[str]:
    """
    Extract a hidden UTF-8 string encoded with sequential row-major RGB LSB encoding.

    Matches the ``stegano.lsb`` identity-generator wire format and fails fast when
    an image does not start with a valid ``"<digits>:"`` length prefix.
    """
    with Image.open(input_image_file) as img:
        if img.mode not in ("RGB", "RGBA"):
            return None

        width, height = img.size
        max_bytes = (width * height * 3) // 8
        pixels = img.load()

        byte_val = 0
        bit_count = 0
        len_buf = bytearray()
        expected_len: Optional[int] = None
        payload = bytearray()

        for row in range(height):
            for col in range(width):
                pixel = pixels[col, row]
                for c in range(3):
                    byte_val = (byte_val << 1) | (pixel[c] & 1)
                    bit_count += 1

                    if bit_count == 8:
                        if expected_len is None:
                            if byte_val == 58:  # ':'
                                if not len_buf:
                                    return None
                                expected_len = int(len_buf.decode("ascii"))
                                if expected_len <= 0 or expected_len > max_bytes:
                                    return None
                            elif 48 <= byte_val <= 57 and len(len_buf) < 10:  # '0'-'9'
                                len_buf.append(byte_val)
                            else:
                                return None
                        else:
                            payload.append(byte_val)
                            if len(payload) == expected_len:
                                try:
                                    return bytes(payload).decode("utf-8")
                                except UnicodeDecodeError:
                                    return None

                        byte_val = 0
                        bit_count = 0

    return None


class ImageEncryptor:
    """
    A class for encrypting and hiding messages or files within images using steganography.
    Uses AES-256-CBC (PyCryptodomex) and sequential RGB/RGBA LSB steganography (Pillow)
    in a wire format compatible with cryptosteganography.
    """

    def __init__(self, key: str):
        """
        Initialize the ImageEncryptor with an encryption key.

        Args:
            key (str): The encryption key used for hiding and retrieving data
        """
        self.block_size = 32
        self.key = hashlib.sha256(key.encode("utf-8")).digest()

    def encrypt_message(self, message: str, image: str) -> Optional[str]:
        """
        Encrypt and hide a text message within an image.

        Args:
            message (str): The message to hide in the image
            image (str): Path to the input image file

        Returns:
            str: Path to the output encrypted image, or None if encryption fails
        """
        print("encrypting")
        filename, _ = os.path.splitext(image)
        print(filename)
        output_filename = filename + "_encrypted.png"

        try:
            data = message.encode("utf-8") if isinstance(message, str) else message
            iv = Random.new().read(AES.block_size)
            cipher = AES.new(self.key, AES.MODE_CBC, iv)
            cypher_data = iv + cipher.encrypt(pad(data, self.block_size))
            encoded_payload = base64.b64encode(cypher_data).decode("ascii")

            _lsb_hide(
                input_filename=image,
                output_filename=output_filename,
                message=encoded_payload,
            )
            return output_filename
        except Exception as e:
            print(f"Error: {e}")
            return None

    def decrypt_message(self, image: str) -> Optional[str]:
        """
        Retrieve and decrypt a hidden message from an image.

        Args:
            image (str): Path to the encrypted image file

        Returns:
            str: The decrypted message, or None if decryption fails
        """
        try:
            encoded_payload = _lsb_reveal(input_image_file=image)
            if not encoded_payload:
                print("No message found in the image.")
                return None

            cypher_data = base64.b64decode(encoded_payload, validate=True)
            if (
                len(cypher_data) < AES.block_size * 2
                or (len(cypher_data) - AES.block_size) % AES.block_size != 0
            ):
                print("No message found in the image.")
                return None

            iv = cypher_data[: AES.block_size]
            ciphertext = cypher_data[AES.block_size :]

            decryption_suite = AES.new(self.key, AES.MODE_CBC, iv)
            decrypted_data = unpad(
                decryption_suite.decrypt(ciphertext),
                self.block_size,
            )
            try:
                decrypted_message = decrypted_data.decode("utf-8")
            except UnicodeDecodeError:
                decrypted_message = decrypted_data

            if decrypted_message:
                return decrypted_message
            else:
                print("No message found in the image.")
                return None
        except (ValueError, binascii.Error, UnidentifiedImageError, FileNotFoundError):
            return None
        except Exception as e:
            print(f"Error: {e}")
            return None
