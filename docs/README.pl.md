# Linux Medical Device Bridge

Drugie życie urządzeń medycznych dzięki współczesnemu Linuksowi.

Projekt pokazuje dwie niezależne, fizycznie sprawdzone ścieżki odbioru danych: Omron HEM-7081-IT (Bluetooth Classic HDP / IEEE 11073) oraz Accu-Chek Instant, wariant 972 mg/dL (BLE Glucose). Dane zapisywane są najpierw lokalnie w chronionych plikach CSV, a następnie mogą trafiać do wybranego przez właściciela prywatnego arkusza Google. Telefon nie jest wymagany przy zwykłym transferze.

![Architektura](architecture.svg)

## Co rozwiązaliśmy

- Omron: w BlueZ 5.85 porównanie trybu kanału HDP korzystało z innej enumeracji niż wartość zwracana przez jądro. Korekta dwóch porównań przywróciła obserwowany transfer.
- Accu-Chek: zatrzymanie własnego skanowania BLE przed połączeniem usunęło obserwowaną przeszkodę w odczycie.
- Świeże zwykłe pomiary z obu urządzeń zostały zapisane w grudniu 2026. Nie jest to kliniczna walidacja urządzeń ani potwierdzenie zgodności innych modeli.

![Korekta BlueZ](bluez-modes.svg)

## Dokumentacja

- [Pobierz wydanie źródłowe v0.1.0-preview i sumy kontrolne](https://github.com/lbudzynowski/linux-medical-device-bridge/releases/tag/v0.1.0-preview)
- [Weryfikacja CI i publikacji](https://github.com/lbudzynowski/linux-medical-device-bridge/actions/runs/48989139781)
- [Instalacja i testy offline (EN)](installation.md)
- [Protokoły, format SFLOAT i diagramy komunikacji (EN)](protocols.md)
- [Bezpieczeństwo i prywatność (EN)](../SECURITY.md)
- [Strona główna projektu (EN)](../README.md)

Kod przenośny, testy i instrukcje instalacji są publicznie dostępne jako eksperymentalna wersja źródłowa **v0.1.0-preview**. Wdrożenie referencyjne i fizyczna interoperacyjność obu urządzeń są potwierdzone. Właściciel potwierdził również instalację i test zmodyfikowanego BlueZ na drugim komputerze. Testy offline wersji publicznej: scenariusz Omrona, 6 testów eksportera Omrona, 16 testów Accu-Chek i 20 przypadków testowych BlueZ (10 przed i 10 po poprawce) — zaliczone. Nie potwierdzono instalacji uogólnionej wersji na czystym systemie, jej uprawnień systemd/D-Bus ani restartu całego hosta. Upstream usunął profil HDP ([commit](https://github.com/bluez/bluez/commit/e2551c5b9809605b402b47d1c8c3b922c9d2acca)); poprawka dotyczy BlueZ 5.85 z HDP. Nie należy obniżać poziomu zabezpieczeń Bluetooth ani cofać aktualizacji bezpieczeństwa w celu uruchomienia projektu.

Licencje: [MIT](../LICENSES/MIT.txt) dla własnego kodu i dokumentacji, [GPL-2.0-or-later](../LICENSES/GPL-2.0-or-later.txt) dla poprawki BlueZ oraz harnessu. [Pochodzenie i zakres licencji](../LICENSES/PROVENANCE.md).

Projekt niezależny, niepowiązany z producentami. Nie zastępuje urządzenia medycznego, alarmu ani porady lekarskiej; weryfikuj dane z wyświetlaczem i nie opieraj decyzji terapeutycznych na tym oprogramowaniu.
