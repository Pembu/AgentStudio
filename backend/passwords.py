"""Salted password hashes, so the hosted server's environment never holds the plain password.

docker-entrypoint.sh hashes STUDIO_PASSWORD (as root) and passes only STUDIO_PASSWORD_HASH on.
Agents run as the same user as the server and could read its environment, but not reverse a hash.
"""
import functools
import hashlib
import secrets

ITERATIONS = 200_000


def make_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


@functools.lru_cache(maxsize=64)  # the browser sends the password on every request; hash it once
def check(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        given = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    except ValueError:
        return False
    return secrets.compare_digest(given, digest)


if __name__ == "__main__":
    import os
    print(make_hash(os.environ["STUDIO_PASSWORD"]))
