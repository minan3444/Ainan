"""API anahtarlarını şifreli saklar.

Ana anahtar TAP_MASTER_KEY ortam değişkeninden, yoksa data/master.key dosyasından gelir.
Dosya yöntemi yalnız veritabanı kopyasının sızmasına karşı korur; kurumda ortam
değişkeni / kasa kullanılmalıdır.
"""
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class Vault:
    def __init__(self, key_file: Path):
        self.key_file = key_file

    def _cipher(self) -> Fernet:
        if key := os.environ.get("TAP_MASTER_KEY"):
            return Fernet(key)
        if not self.key_file.exists():
            self.key_file.parent.mkdir(parents=True, exist_ok=True)
            handle = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(handle, "wb") as file:
                file.write(Fernet.generate_key())
        return Fernet(self.key_file.read_bytes())

    def encrypt(self, text: str) -> str:
        return self._cipher().encrypt(text.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._cipher().decrypt(token.encode()).decode()
        except InvalidToken:
            raise ValueError("kayıtlı anahtar çözülemedi; anahtarı yeniden girin") from None
