# Casa Network

Magyar nyelvű hálózati áttekintő Home Assistanthoz. A sötét, aranyszínű üvegkártyákon a már létező Home Assistant-entitások értékei jelennek meg. A panel a rendszergazdák oldalsávjában érhető el.

## Telepítés

Az első tesztverzióhoz Home Assistant 2026.12.0 vagy újabb szükséges.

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
