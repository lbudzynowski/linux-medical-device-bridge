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

- [Protokoły, format SFLOAT i diagramy komunikacji (EN)](protocols.md)
- [Bezpieczeństwo i prywatność (EN)](../SECURITY.md)
- [Strona główna projektu (EN)](../README.md)

Kod przenośny i instrukcje instalacji są na etapie przeglądu przed publikacją. Nie potwierdzono odtworzenia na czystym systemie ani restartu całego hosta. Nie należy obniżać poziomu zabezpieczeń Bluetooth ani cofać aktualizacji bezpieczeństwa w celu uruchomienia projektu.

Projekt niezależny, niepowiązany z producentami. Nie zastępuje urządzenia medycznego, alarmu ani porady lekarskiej; weryfikuj dane z wyświetlaczem i nie opieraj decyzji terapeutycznych na tym oprogramowaniu.
