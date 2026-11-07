// Replace ONLY the five initial main/move instructions of crm_gate.
ldrh w2,[x0,#0x114]
bic w2,w2,#0x300
cbnz w2,crm_gate_fail
