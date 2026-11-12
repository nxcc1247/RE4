"""Run one full emulator at a time, releasing its callback cycle after each case."""
import gc

def run_cases(check,cases):
    results=[]
    for case in cases:
        results.append(check(case))
        gc.collect()
    return results
