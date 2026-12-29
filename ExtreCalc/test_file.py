from bigdecimal import BigDecimal
from decimal import Decimal
import math
import time
import random

print("-- FLOAT --")
timeStart = time.perf_counter_ns()
for _ in range(1000):
    number = random.randint(1,1000000000000)
    x = math.log10(number)
print(str((time.perf_counter_ns()-timeStart)//1000)+" ns")
print("-- DECIMAL --")
timeStart = time.perf_counter_ns()
for _ in range(1000):
    number = random.randint(1,1000000000000)
    x = Decimal.log10(Decimal(number))
print(str((time.perf_counter_ns()-timeStart)//1000)+" ns")
print("-- BIGDECIMAL NORMAL --")
timeStart = time.perf_counter_ns()
for _ in range(1000):
    number = random.randint(1,1000000000000)
    x = BigDecimal.log10(BigDecimal.parse(str(number)))
print(str((time.perf_counter_ns()-timeStart)//1000)+" ns")
print("-- BIGDECIMAL POWER --")
timeStart = time.perf_counter_ns()
for _ in range(1000):
    number = random.randint(1,1000000000000)
    x = BigDecimal.log10pow(BigDecimal.parse(str(number)))
print(str((time.perf_counter_ns()-timeStart)//1000)+" ns")