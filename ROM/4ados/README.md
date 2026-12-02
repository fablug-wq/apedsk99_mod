# 4A DOS APEDSK

`4ADOSC.BIN` (ROM, 8K) and `4ADOSG.BIN` (GROM, 6K) are the `cart/menu` build of
[fablug-wq/4ADOS_APEDSK99](https://github.com/fablug-wq/4ADOS_APEDSK99): 4A DOS
(Monty Schmidt, 1987; the FinalGROM 99 version of JediMatt42 / Tursi) with the
APEDSK99 commands, at commit b252391 (ADSR from 4A DOS). `ROM/build.sh` puts the ROM in bank 8 of `APETERMC.bin` and
makes `APETERMG.bin` from the GROM, its program list replaced by the menu of
`ROM/grom.gpl`. To update them, copy the new `cart/menu` files here.
