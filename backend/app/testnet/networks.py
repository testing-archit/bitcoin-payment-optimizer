"""Supported Bitcoin test networks. Mainnet is deliberately absent."""

from dataclasses import dataclass

from embit.networks import NETWORKS

# Signet, testnet3/4 and regtest share the same WIF/address prefixes, so one embit
# parameter set serves every supported network.
EMBIT_TEST_PARAMS = NETWORKS["signet"]
TESTNET_WIF_PREFIX = 0xEF


@dataclass(frozen=True)
class TestNetwork:
    key: str
    name: str
    esplora_url: str
    explorer_url: str
    faucet_url: str
    block_interval_minutes: float


TEST_NETWORKS: dict[str, TestNetwork] = {
    "mutinynet": TestNetwork(
        key="mutinynet",
        name="Mutinynet (Signet, 30-second blocks)",
        esplora_url="https://mutinynet.com/api",
        explorer_url="https://mutinynet.com",
        faucet_url="https://faucet.mutinynet.com",
        block_interval_minutes=0.5,
    ),
    "signet": TestNetwork(
        key="signet",
        name="Bitcoin Signet",
        esplora_url="https://mempool.space/signet/api",
        explorer_url="https://mempool.space/signet",
        faucet_url="https://signetfaucet.com",
        block_interval_minutes=10.0,
    ),
    "testnet4": TestNetwork(
        key="testnet4",
        name="Bitcoin Testnet4",
        esplora_url="https://mempool.space/testnet4/api",
        explorer_url="https://mempool.space/testnet4",
        faucet_url="https://mempool.space/testnet4/faucet",
        block_interval_minutes=10.0,
    ),
}


def resolve_network(key: str, esplora_override: str | None = None) -> TestNetwork:
    """Return a supported test network, refusing anything else (including mainnet)."""
    network = TEST_NETWORKS.get(key.strip().lower())
    if network is None:
        raise ValueError(
            f"Unsupported TESTNET_NETWORK '{key}'. Choose one of: {', '.join(TEST_NETWORKS)}"
        )
    if esplora_override:
        return TestNetwork(**{**network.__dict__, "esplora_url": esplora_override.rstrip("/")})
    return network
