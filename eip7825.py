"""EIP-7825 transaction gas limit cap simulator (pure Python, no deps).

EIP-7825 caps the gas limit of a single transaction at 2**24 =
16,777,216 gas. The block gas limit can keep growing, but no one
transaction may claim more than the cap, which bounds the worst-case
execution time of a single transaction and forces very large jobs to
be split across several transactions.

This module models the cap, how it interacts with a block gas limit,
and how to split a large amount of execution work into cap-sized
transactions (each paying the 21,000 intrinsic gas of a plain tx).

Run the doctests with:  python3 -m doctest eip7825.py -v
Run a small demo with:  python3 eip7825.py
"""

MAX_TX_GAS_LIMIT = 2 ** 24  # 16,777,216
INTRINSIC_GAS = 21_000


def is_valid_tx_gas_limit(gas_limit: int) -> bool:
    """True if a transaction may declare this gas limit under EIP-7825.

    >>> is_valid_tx_gas_limit(21_000)
    True
    >>> is_valid_tx_gas_limit(MAX_TX_GAS_LIMIT)
    True
    >>> is_valid_tx_gas_limit(MAX_TX_GAS_LIMIT + 1)
    False
    >>> is_valid_tx_gas_limit(30_000_000)
    False
    >>> is_valid_tx_gas_limit(0)
    False
    >>> is_valid_tx_gas_limit(-1)
    False
    """
    return 0 < gas_limit <= MAX_TX_GAS_LIMIT


def overshoot(gas_limit: int) -> int:
    """Gas by which a limit exceeds the cap (0 when it fits).

    >>> overshoot(21_000)
    0
    >>> overshoot(MAX_TX_GAS_LIMIT)
    0
    >>> overshoot(30_000_000)
    13222784
    """
    return max(0, gas_limit - MAX_TX_GAS_LIMIT)


def headroom(gas_limit: int) -> int:
    """Unused room below the cap for a valid limit (0 at/over the cap).

    >>> headroom(21_000)
    16756216
    >>> headroom(MAX_TX_GAS_LIMIT)
    0
    >>> headroom(30_000_000)
    0
    """
    return max(0, MAX_TX_GAS_LIMIT - gas_limit)


def max_execution_gas() -> int:
    """Execution gas available in one max-size transaction.

    The declared limit must also cover the 21,000 intrinsic gas.

    >>> max_execution_gas()
    16756216
    """
    return MAX_TX_GAS_LIMIT - INTRINSIC_GAS


def max_share_of_block(block_gas_limit: int) -> float:
    """Largest fraction of a block one transaction may occupy.

    >>> round(max_share_of_block(30_000_000), 4)
    0.5592
    >>> round(max_share_of_block(45_000_000), 4)
    0.3728
    >>> max_share_of_block(MAX_TX_GAS_LIMIT)
    1.0
    >>> round(max_share_of_block(60_000_000), 4)
    0.2796
    """
    if block_gas_limit <= 0:
        raise ValueError("block_gas_limit must be positive")
    return min(1.0, MAX_TX_GAS_LIMIT / block_gas_limit)


def min_txs_to_fill_block(block_gas_limit: int) -> int:
    """Fewest max-size transactions needed to fill a block completely.

    With a 30M block limit one transaction can no longer fill the
    block alone; at least two are needed. A 60M block needs four.

    >>> min_txs_to_fill_block(15_000_000)
    1
    >>> min_txs_to_fill_block(MAX_TX_GAS_LIMIT)
    1
    >>> min_txs_to_fill_block(30_000_000)
    2
    >>> min_txs_to_fill_block(45_000_000)
    3
    >>> min_txs_to_fill_block(60_000_000)
    4
    """
    if block_gas_limit <= 0:
        raise ValueError("block_gas_limit must be positive")
    return -(-block_gas_limit // MAX_TX_GAS_LIMIT)


def split_execution(execution_gas: int) -> list[int]:
    """Split execution work into per-transaction declared gas limits.

    Each transaction pays INTRINSIC_GAS on top of its execution chunk,
    and no declared limit may exceed the cap, so each chunk holds at
    most max_execution_gas() of work. Returns the declared gas limit
    of every transaction, full ones first.

    >>> split_execution(0)
    []
    >>> split_execution(100_000)
    [121000]
    >>> split_execution(max_execution_gas())
    [16777216]
    >>> split_execution(max_execution_gas() + 1)
    [16777216, 21001]
    >>> split_execution(50_000_000)
    [16777216, 16777216, 16508568]
    >>> all(is_valid_tx_gas_limit(g) for g in split_execution(123_456_789))
    True
    """
    if execution_gas < 0:
        raise ValueError("execution_gas must be non-negative")
    limits = []
    remaining = execution_gas
    while remaining > 0:
        chunk = min(remaining, max_execution_gas())
        limits.append(chunk + INTRINSIC_GAS)
        remaining -= chunk
    return limits


def split_overhead(execution_gas: int) -> int:
    """Extra intrinsic gas paid because work had to be split.

    One transaction always pays 21,000 intrinsic gas; every extra
    transaction forced by the cap pays another 21,000.

    >>> split_overhead(100_000)
    0
    >>> split_overhead(max_execution_gas())
    0
    >>> split_overhead(max_execution_gas() + 1)
    21000
    >>> split_overhead(50_000_000)
    42000
    """
    txs = split_execution(execution_gas)
    return max(0, len(txs) - 1) * INTRINSIC_GAS


def blocks_needed(execution_gas: int, block_gas_limit: int) -> int:
    """Blocks needed for split work, packing whole txs into blocks.

    Transactions are packed greedily in order; a transaction never
    straddles two blocks.

    >>> blocks_needed(100_000, 30_000_000)
    1
    >>> blocks_needed(50_000_000, 30_000_000)
    3
    >>> blocks_needed(50_000_000, 60_000_000)
    1
    >>> blocks_needed(0, 30_000_000)
    0
    """
    if block_gas_limit <= 0:
        raise ValueError("block_gas_limit must be positive")
    blocks = 0
    room = 0
    for limit in split_execution(execution_gas):
        if limit > block_gas_limit:
            raise ValueError("a single transaction exceeds the block gas limit")
        if limit > room:
            blocks += 1
            room = block_gas_limit
        room -= limit
    return blocks


if __name__ == "__main__":
    print(f"EIP-7825 cap: {MAX_TX_GAS_LIMIT:,} gas per transaction")
    for block in (30_000_000, 45_000_000, 60_000_000):
        share = max_share_of_block(block)
        print(
            f"block limit {block:,}: one tx fills at most {share:.1%}, "
            f"at least {min_txs_to_fill_block(block)} txs to fill"
        )
    work = 50_000_000
    print(f"{work:,} execution gas splits into {split_execution(work)}")
    print(f"split overhead: {split_overhead(work):,} gas")
