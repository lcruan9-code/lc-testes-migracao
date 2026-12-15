#!/bin/bash
# vm_job.sh <job.json> <id> : envia o job para a fila da VM, aguarda e baixa o resultado em vm_resultados/<id>
O="-i $HOME/.ssh/lc_vm -o BatchMode=yes"; H=${LC_VM_HOST:-mig@172.19.209.120}; ID=$2  # IP da Default Switch muda a cada boot
Q='2>&1 | grep -v -i "post-quantum\|store now\|server may"'
scp -q $O "$1" "$H:C:/fila_tela/pendente/$ID.tmp" 2>/dev/null
ssh $O $H "powershell -NoProfile -Command \"Rename-Item 'C:\\fila_tela\\pendente\\$ID.tmp' '$ID.json'\"" 2>/dev/null
for i in $(seq 1 ${3:-60}); do
  sleep 6
  R=$(ssh $O $H "powershell -NoProfile -Command \"Test-Path 'C:\\fila_tela\\feito\\$ID\\resultado.json'\"" 2>/dev/null)
  [ "$R" = "True" ] && break
done
echo "pronto=$R"
mkdir -p "vm_resultados/$ID"
scp -q -r $O "$H:C:/fila_tela/feito/$ID/*" "vm_resultados/$ID/" 2>/dev/null
python - "$ID" <<'PY'
import json, sys
r = json.load(open(f"vm_resultados/{sys.argv[1]}/resultado.json", encoding="utf-8"))
print("ok", r["ok"])
for e in r["etapas"]:
    print(e["nome"], e["ok"], e.get("msg", e.get("erro", "")), e["imagens"])
PY
