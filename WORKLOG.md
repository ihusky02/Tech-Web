# Tech-Web — Dziennik zakończonych prac (Worklog)

## 2026-12-27

### Zakończone prace

1. **Wybór domyślnej wyszukiwarki przy pierwszym uruchomieniu i w ustawieniach**
   - Dodano wspólny rejestr wyszukiwarek (`python/search_engines.py`) z **Google** ustawionym jako pierwsza i domyślna wyszukiwarka (dalej: DuckDuckGo, Startpage, Brave Search, Ecosia, Qwant, Bing).
   - Rozbudowano ekran pierwszego uruchomienia (`qml/pages/FirstRunProfilePage.qml`, `qml/harbour-tech-web.qml`, `engine/techweb-entry.sh`) o wybór wyszukiwarki (nowe instalacje: wybór wyszukiwarki + profilu; istniejące instalacje w trybie Dorosły: jednorazowy wybór wyszukiwarki).
   - Dodano możliwość późniejszej zmiany wyszukiwarki zarówno w aplikacji (`qml/pages/SearchEnginePage.qml` w menu `MainPage.qml`), jak i we wspólnych ustawieniach **Ustawienia → System → TechApps → Tech-Web** (`techapps-settings/plugin/TechWebSettingsPage.qml`, `techweb_settings_helper.py`, z ochroną 6-cyfrowym PIN-em w profilu Dziecko).
   - Podpięto dynamiczną obsługę wybranej wyszukiwarki w `python/techweb_backend.py`, `engine/techweb-control-bridge.py`, `engine/techweb-launch.sh`, `engine/techweb-compositor.qml` oraz `engine/techweb-control-ext/background.js` — zmiana działa natychmiast w pasku adresu i nowych kartach bez restartu silnika.

2. **Przebudowa widoku głównego i oczyszczenie szuflady przeglądarki**
   - Usunięto z `qml/pages/MainPage.qml` karty `Profil: Dorosły`, `Chromium gotowe` (karta instalacji silnika wyświetla się teraz tylko gdy Chromium nie jest jeszcze zainstalowane) oraz sekcję `Aplikacje WebApp / PWA`.
   - Oczyszczono szufladę głównego okna przeglądarki (`engine/techweb-compositor.qml`) nad sekcją **OTWARTE KARTY** — usunięto przyciski `Do Tech-Calendar`, `Aktualizacje` oraz przełącznik `Kanał: Stable/Alpha` (przełącznik kanału aktualizacji pozostał scentralizowany w ustawieniach TechApps dla wszystkich aplikacji pakietu Tech: Tech-Web, Tech-Calendar, Tech-Music i Tech-Message).

3. **Interaktywne `Zakładki` z folderami i osobnymi stronami**
   - Zastąpiono sekcję `SZYBKIE ZAKŁADKI` klikalnym menedżerem **Zakładki** (`python/bookmarks_store.py`, endpointy `/bookmarks/*` w `engine/techweb-control-bridge.py`, panel `bookmarksSheet` w `engine/techweb-compositor.qml`).
   - Dodano możliwość tworzenia i usuwania folderów grupujących strony (usunięcie folderu bezpiecznie przenosi jego strony na listę główną bez utraty danych), dodawania pojedynczych stron bezpośrednio bez folderu, przenoszenia stron między folderami oraz zapisu bieżącej strony jednym kliknięciem.
   - Poprawiono układ kart zakładek — przycisk `✕` i akcja folderu są zakotwiczone skrajnie po prawej stronie bez nakładania się na tytuł.

4. **Dłuższe przytrzymanie strony / adresu → Menu akcji**
   - Dodano obsługę dłuższego przytrzymania na stronie internetowej / linku (`content.js` → `background.js` → `techweb-control-bridge.py`), w polu wpisywania adresu (`urlInputHoldArea`), na dolnym pasku adresu (`urlBarPill`), na otwartych kartach oraz na wpisach w zakładkach.
   - Menu akcji oferuje **`Kopiuj adres`** (natywny schowek) oraz **`Dodaj do zakładek`**, które od razu otwiera ekran **Zakładek** z wyborem wklejenia strony do istniejącego/nowego folderu lub jako osobny element.

5. **Przejście na natywną klawiaturę Sailfish OS (`maliit-server` / Jolla Keyboard)**
   - Utworzono asynchroniczny mostek P2P D-Bus Maliit (`engine/techweb-maliit-im.py`) z obsługą polskich podpowiedzi/autokorekty (`preedit`/`commitString` + `backspaces` w `content.js`), trybem URL w pasku adresu i automatycznym pozycjonowaniem nad rzeczywistą wysokością klawiatury (`updateInputMethodArea`).
   - Włączono natywną klawiaturę Sailfish OS w `engine/techweb-compositor.qml` (z zachowaniem klawiatury QML wyłącznie jako fallbacku poza Sailfish OS) i zweryfikowano działanie na żywo na Fairphone 5.

6. **Kontrola rodzicielska i profil Dziecko (włączone do wydania alpha)**
   - Dołączono pełny moduł kontroli rodzicielskiej (`python/parental_core.py`), ekran dziennika audytu (`techapps-settings/plugin/TechWebAuditPage.qml`) oraz zestaw testów jednostkowych.

7. **Testy i weryfikacja**
   - Dodano testy jednostkowe: `tests/test_search_engines.py`, `tests/test_bookmarks_folders.py`, `tests/test_maliit_im.py` (łącznie 39 testów jednostkowych — wszystkie zaliczone).
