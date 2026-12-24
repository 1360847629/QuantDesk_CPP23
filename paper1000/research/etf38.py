"""Offline comparison of dynamic SPY entry budgets with fixed allocations."""
from research.etf37 import main

if __name__ == "__main__":
    main(("hybrid", "dynamic", "fixed50", "fixed75", "passive"))
