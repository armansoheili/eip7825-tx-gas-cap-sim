# eip7825-tx-gas-cap-sim

A tiny, dependency-free Python simulator of **EIP-7825**, which caps the
gas limit of a single Ethereum transaction at `2**24 = 16,777,216` gas.

The block gas limit can keep growing, but no one transaction may claim
more than the cap. That bounds the worst-case execution time of a single
transaction and forces very large jobs to be split across several
transactions.

## What it models

- `is_valid_tx_gas_limit(gas_limit)` — whether a declared limit fits the cap
- `overshoot` / `headroom` — how far a limit is over / under the cap
- `max_execution_gas()` — execution room in one max-size transaction
  (cap minus the 21,000 intrinsic gas)
- `max_share_of_block(block_gas_limit)` — largest fraction of a block one
  transaction may occupy (about 55.9% of a 30M block, 28.0% of a 60M block)
- `min_txs_to_fill_block(block_gas_limit)` — fewest max-size transactions
  needed to fill a block (2 for 30M, 4 for 60M)
- `split_execution(execution_gas)` — declared gas limits for splitting a
  large job into cap-sized transactions
- `split_overhead(execution_gas)` — extra intrinsic gas paid for splitting
- `blocks_needed(execution_gas, block_gas_limit)` — blocks required when
  the split transactions are packed greedily

## Run

```bash
python3 eip7825.py                 # small demo
python3 -m doctest eip7825.py -v    # doctests
```

Example: 50,000,000 gas of execution work no longer fits in one
transaction. It splits into declared limits of
`[16777216, 16777216, 16508568]`, paying 42,000 gas of extra
intrinsic overhead for the two additional transactions.
