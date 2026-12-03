"""Provider adapters exposing one synthetic scenario through future-compatible interfaces."""

from app.core.schemas import LightningGraphData, MempoolState, Scenario, UTXO
from app.providers.interfaces import BitcoinDataProvider, LightningDataProvider


class SyntheticBitcoinProvider(BitcoinDataProvider):
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario

    def get_mempool_state(self) -> MempoolState:
        return self.scenario.mempool_state

    def get_fee_estimates(self) -> dict[str, float]:
        mempool = self.scenario.mempool_state
        return {
            "low": mempool.low_priority_fee_rate,
            "medium": mempool.medium_priority_fee_rate,
            "high": mempool.high_priority_fee_rate,
        }

    def get_wallet_utxos(self) -> list[UTXO]:
        return self.scenario.wallet_utxos


class SyntheticLightningProvider(LightningDataProvider):
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario

    def get_graph(self) -> LightningGraphData:
        return self.scenario.lightning_graph

    def get_channels(self) -> LightningGraphData:
        return self.scenario.lightning_graph

    def get_route_statistics(self) -> dict[str, float]:
        channels = self.scenario.lightning_graph.channels
        return {
            "channel_count": float(len(channels)),
            "mean_historical_success_rate": sum(
                channel.historical_success_rate for channel in channels
            )
            / max(len(channels), 1),
        }
