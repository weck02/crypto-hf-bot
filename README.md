# Crypto HF Bot (Homerun-alapú, Ubuntu Minimal + Dashboard)

Könnyűsúlyú, eseményvezérelt Python predikciós piaci kereskedő bot mind a 8 Homerun kripto/HF stratégiával, több ingyenes Polygon RPC failoverrel, L2 adatgyűjtővel, walk-forward backtesterrel és beépített Homerun-típusú webes dashboarddal.

## Gyors indítás Ubuntun

```bash
chmod +x deploy/install_ubuntu.sh && ./deploy/install_ubuntu.sh
.venv/bin/python -O main.py --mode shadow --record --dashboard-port 8080
```

A dashboard ezután elérhető böngészőből: `http://<szerver-ip>:8080`
