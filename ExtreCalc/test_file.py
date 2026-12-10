from expantanum import ExpantaNum

x = ExpantaNum(sign = 1,array = ExpantaNum.arrow(3,4,3).array,layer = 62)

normal = x.to_str()
fancy = x.to_str(True)

a = ExpantaNum.from_str(normal)
b = ExpantaNum.from_str(fancy)

print("NORMAL: " + normal)
print("FANCY: " + fancy)
print("NORMAL FROM: " + a.to_str())
print("FANCY FROM: " + b.to_str())
print("ARRAYS: ")
print(x.array)
print(a.array)
print(b.array)