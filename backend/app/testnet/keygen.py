"""Create a fresh test-network key and store it in backend/.env.

Usage (inside backend/):  python -m app.testnet.keygen
The key only works on test networks; the wallet refuses mainnet keys and addresses.
"""

import secrets
from pathlib import Path

from embit import ec

from app.testnet.networks import EMBIT_TEST_PARAMS
from app.testnet.wallet import TestnetWallet

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def main() -> None:
    existing = ENV_PATH.read_text() if ENV_PATH.exists() else ""
    if "TESTNET_WALLET_WIF=" in existing:
        print(f"TESTNET_WALLET_WIF already exists in {ENV_PATH}; leaving it unchanged.")
        return
    wif = ec.PrivateKey(secrets.token_bytes(32)).wif(EMBIT_TEST_PARAMS)
    wallet = TestnetWallet(wif)
    separator = "" if not existing or existing.endswith("\n") else "\n"
    with ENV_PATH.open("a") as handle:
        handle.write(f"{separator}TESTNET_NETWORK=mutinynet\nTESTNET_WALLET_WIF={wif}\n")
    print(f"Saved a new test-network key to {ENV_PATH}")
    print(f"Wallet address: {wallet.address}")
    print("Fund it at https://faucet.mutinynet.com, then restart the API.")


if __name__ == "__main__":
    main()
