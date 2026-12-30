# Casa Network

Magyar nyelvű hálózati áttekintő Home Assistanthoz. A sötét, aranyszínű üvegkártyákon a már létező Home Assistant-entitások értékei jelennek meg. A panel a rendszergazdák oldalsávjában érhető el.

## Telepítés

A telepítéshez Home Assistant 2026.12.0 vagy újabb szükséges.

1. A HACS egyéni tárolóihoz add hozzá a https://github.com/cia1977/casa-network címet **Integráció** típusú tárolóként. Töltsd le a Casa Networköt.
2. Kézi telepítés esetén az első lépés helyett másold a csomagból a teljes `custom_components/casa_network` mappát a `/config/custom_components/` könyvtárba.
3. Indítsd újra a Home Assistantot. A **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása** menüben válaszd a **Casa Network** elemet.
4. A Casa Network **Beállítás** gombjával csoportonként válaszd ki és mentsd az adatforrásokat. Frissítsd a böngészőt, majd nyisd meg a Casa Network oldalsávot.

## Mit válasszak ki?

- **Router** – WAN-kapcsolat (bekapcsolt állapot jelent működő kapcsolatot), késleltetés, le- és feltöltés, kliensszám, CPU és memória. Synology SRM esetén a router integrációja által biztosított szenzorok közül válassz. A router helyi elérhetősége önmagában nem jelzi az internetkapcsolatot.
- **Kábelmodem** – DOCSIS állapot, vételi és adási szint, jel-zaj viszony, hibák, hőmérséklet és üzemidő. Csak a modem adatforrásában elérhető értékeket rendeld hozzá. Több csatorna esetén a kiválasztott szenzor értéke látszik.
- **Rendszer** – Synology DSM, négy lemez, kötet, Home Assistant System Monitor és biztonsági mentés. Első indításkor néhány gyakori magyar entitásnév alapján előre kitölti a létező forrásokat. Ellenőrizd a hozzárendeléseket.
- **Áttekintés** – a fő értékek és a kiválasztott források állapota. Az előzményekhez a Home Assistantnak naplóznia kell az adott entitást.

Minden mező opcionális. Az ismeretlen WAN-állapotot a rendszer külön kezeli a kapcsolatszakadástól. A hiányzó értékek száma csak a hozzárendelt forrásokra vonatkozik. A panel nem kér eszközjelszót, nem kapcsolódik közvetlenül a hálózati eszközökhöz, és nem gyűjt böngészési vagy tévénézési előzményeket. Az adatforrások telepítése és beállítása külön feladat.

## Ellenőrzés

Futtasd a tároló gyökeréből a `python3 tests/check.py` és a `node tests/panel.cjs` parancsot. A tesztek szimulált adatokkal futnak. A valódi eszközökkel végzett kipróbálás még hátravan.

## Synology SRM automatikus felismerése · 0.2.0

A [Synology SRM Router](https://github.com/eizedev/ha-synology-srm-router) beállítása után indítsd újra a Home Assistantot vagy töltsd újra a Casa Network integrációt. A panel induláskor a Home Assistant entitásjegyzékéből választ. Az automatikus értékek a panelen láthatók, a beállítások üres mezői kézi felülbírálásra szolgálnak. A Router és internet menüben az automatikus párosítás kikapcsolható.

A WAN-kártya az SRM IPv4-kapcsolatának állapotát mutatja. A fizikai portok állapota ettől független. A forgalmi értékek az SRM által közölt összesített sebességek. A NAT-jelzésből önmagában nem derül ki, elérhető-e a kezelőfelület az internetről. A válaszidő és a modem méréseihez külön adatforrás kell.
