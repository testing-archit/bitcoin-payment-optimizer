"""Single-key P2WPKH test-network wallet: key loading, address checks, signing.

Safety guarantees enforced here rather than in callers:
- only WIF keys with the test-network prefix (0xef) load; a mainnet key raises;
- only test-network addresses (tb1…, m…, n…, 2…) are accepted as recipients.
"""

from dataclasses import dataclass
from math import ceil

from embit import base58, ec, script
from embit.transaction import Transaction, TransactionInput, TransactionOutput

from app.core.schemas import UTXO
from app.testnet.networks import EMBIT_TEST_PARAMS, TESTNET_WIF_PREFIX


class TestnetSafetyError(ValueError):
    """Raised when a key, address or amount could touch mainnet or break a safety limit."""


def load_testnet_key(wif: str) -> ec.PrivateKey:
    """Parse a WIF private key, refusing anything that is not a test-network key."""
    try:
        payload = base58.decode_check(wif.strip())
    except Exception as error:
        raise TestnetSafetyError("TESTNET_WALLET_WIF is not a valid WIF key") from error
    if payload[0] != TESTNET_WIF_PREFIX:
        raise TestnetSafetyError(
            "TESTNET_WALLET_WIF is not a test-network key. Mainnet keys are refused."
        )
    return ec.PrivateKey.from_wif(wif.strip())


def validate_testnet_address(address: str) -> script.Script:
    """Validate a recipient address and return its scriptPubKey (test networks only)."""
    candidate = address.strip()
    lowered = candidate.lower()
    if lowered.startswith("tb1"):
        if candidate not in (lowered, candidate.upper()):
            raise TestnetSafetyError("Bech32 address mixes upper and lower case")
        candidate = lowered
    elif not candidate[:1] in {"m", "n", "2"}:
        raise TestnetSafetyError(
            "Only test-network addresses (tb1…, m…, n…, 2…) are accepted. "
            "Mainnet addresses (bc1…, 1…, 3…) are refused."
        )
    try:
        return script.address_to_scriptpubkey(candidate)
    except Exception as error:
        raise TestnetSafetyError(f"Invalid test-network address: {address}") from error


@dataclass(frozen=True)
class SignedTransaction:
    raw_hex: str
    txid: str
    vsize: int
    weight: int
    fee_sat: int
    fee_rate_sat_vb: float
    change_sat: int


class TestnetWallet:
    def __init__(self, wif: str) -> None:
        self._key = load_testnet_key(wif)
        self.public_key = self._key.get_public_key()
        self.script_pubkey = script.p2wpkh(self.public_key)
        self.address = self.script_pubkey.address(EMBIT_TEST_PARAMS)

    def build_signed(
        self,
        inputs: list[UTXO],
        recipient: str,
        amount_sat: int,
        change_sat: int,
        minimum_fee_rate_sat_vb: float,
    ) -> SignedTransaction:
        """Build and sign a transaction spending exactly the chosen coins.

        The fee is whatever the inputs leave after the payment and change, i.e. the value the
        selection algorithm computed from its size model. If the real signed size turns out
        larger than that model assumed (e.g. a taproot recipient), the shortfall is taken from
        change so the real fee rate never drops below `minimum_fee_rate_sat_vb`.
        """
        if not inputs:
            raise TestnetSafetyError("No inputs were selected")
        total_in = sum(utxo.value_sat for utxo in inputs)
        recipient_script = validate_testnet_address(recipient)
        signed = self._sign(inputs, recipient_script, amount_sat, change_sat)
        required_fee = ceil(signed.vsize * minimum_fee_rate_sat_vb)
        shortfall = required_fee - (total_in - amount_sat - change_sat)
        if shortfall > 0:
            if change_sat - shortfall < 546:
                raise TestnetSafetyError(
                    "The real signed size exceeds the model estimate and there is no change "
                    "to absorb the difference. Re-plan with a slightly different amount."
                )
            signed = self._sign(inputs, recipient_script, amount_sat, change_sat - shortfall)
        return signed

    def _sign(
        self,
        inputs: list[UTXO],
        recipient_script: script.Script,
        amount_sat: int,
        change_sat: int,
    ) -> SignedTransaction:
        outputs = [TransactionOutput(amount_sat, recipient_script)]
        if change_sat > 0:
            outputs.append(TransactionOutput(change_sat, self.script_pubkey))
        # BIP-69 output ordering avoids leaking which output is change.
        outputs.sort(key=lambda o: (o.value, o.script_pubkey.data))
        return self._sign_outputs(inputs, outputs, change_sat)

    def build_fan_out(self, inputs: list[UTXO], output_values: list[int]) -> SignedTransaction:
        """Sign a self-payment splitting the given coins into several outputs (demo setup)."""
        outputs = [TransactionOutput(value, self.script_pubkey) for value in output_values]
        return self._sign_outputs(inputs, outputs, change_sat=0)

    def _sign_outputs(
        self, inputs: list[UTXO], outputs: list[TransactionOutput], change_sat: int
    ) -> SignedTransaction:
        ordered_inputs = sorted(inputs, key=lambda u: (u.txid, u.output_index))
        # nSequence 0xfffffffd signals replace-by-fee so a stuck test transaction can be bumped.
        tx = Transaction(
            vin=[
                TransactionInput(bytes.fromhex(u.txid), u.output_index, sequence=0xFFFFFFFD)
                for u in ordered_inputs
            ],
            vout=outputs,
        )
        script_code = script.p2pkh(self.public_key)
        for index, utxo in enumerate(ordered_inputs):
            digest = tx.sighash_segwit(index, script_code, utxo.value_sat)
            tx.vin[index].witness = script.witness_p2wpkh(self._key.sign(digest), self.public_key)
        full_size = len(tx.serialize())
        stripped_size = len(
            Transaction(
                vin=[TransactionInput(i.txid, i.vout, sequence=i.sequence) for i in tx.vin],
                vout=tx.vout,
            ).serialize()
        )
        weight = stripped_size * 3 + full_size
        vsize = ceil(weight / 4)
        fee = sum(u.value_sat for u in inputs) - sum(o.value for o in outputs)
        return SignedTransaction(
            raw_hex=tx.serialize().hex(),
            txid=tx.txid().hex(),
            vsize=vsize,
            weight=weight,
            fee_sat=fee,
            fee_rate_sat_vb=round(fee / vsize, 3),
            change_sat=change_sat,
        )
