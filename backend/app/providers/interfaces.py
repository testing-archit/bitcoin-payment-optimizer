"""Read-only data-provider contracts. Signing and broadcasting live only in app.testnet."""

from abc import ABC, abstractmethod

from app.core.schemas import LightningGraphData, MempoolState, UTXO


class BitcoinDataProvider(ABC):
    """Read-only interface for future Bitcoin data integrations."""

    @abstractmethod
    def get_mempool_state(self) -> MempoolState: ...

    @abstractmethod
    def get_fee_estimates(self) -> dict[str, float]: ...

    @abstractmethod
    def get_wallet_utxos(self) -> list[UTXO]: ...


class LightningDataProvider(ABC):
    """Read-only interface for future Lightning graph/statistics integrations."""

    @abstractmethod
    def get_graph(self) -> LightningGraphData: ...

    @abstractmethod
    def get_channels(self) -> LightningGraphData: ...

    @abstractmethod
    def get_route_statistics(self) -> dict[str, float]: ...
