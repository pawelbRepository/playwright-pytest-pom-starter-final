# ShopMock — przewodnik uruchamiania testów

Zebrane instrukcje: szybka weryfikacja, pełne przebiegi równoległe, rzeczy warte sprawdzenia
oraz obsługa sesji przeglądarki (profil / `storage_state`).

**Zawartość**

1. Przygotowanie terminala
2. Szybka weryfikacja (KROK 1–3)
3. Pełny przebieg v2 równolegle — dwufazowo
4. Rzeczy warte sprawdzenia
5. Sesje przeglądarki — FLOW A / B / C
6. Zasiane defekty (kanarki)

> **Nie ma skryptu uruchomieniowego.** `run_live.ps1` został usunięty: był tylko dla
> PowerShella (więc CI i użytkownicy nie-Windows i tak potrzebowali gołych komend), stanowił
> drugie źródło prawdy, które trzeba było aktualizować przy każdej zmianie frameworka, a cztery
> z ośmiu defektów jednego dnia pochodziły właśnie z niego. Jedyna rzecz z niego warta
> zachowania — sprawdzanie, czy SUT odpowiada — przeniosła się do `tests/conftest.py`, gdzie
> chroni **każdy** punkt wejścia. Wszystkie komendy poniżej to zwykły `pytest`.

---

## 1. Przygotowanie terminala

**Raz na repozytorium** — skopiuj szablon i uzupełnij hasła:

```powershell
Copy-Item .env.example .env
if (-not (Test-Path config\environments.json)) {
    Copy-Item config\environments.example.json config\environments.json
}
```

`.env` leży w korzeniu repo i jest wczytywany do środowiska procesu przy starcie pytesta,
więc obowiązuje w **każdym** oknie. `.env` jest w `.gitignore`, `.env.example` nie — dlatego
świeży klon ma co skopiować.

**W każdym nowym oknie** wystarczy aktywacja wirtualnego środowiska:

```powershell
.\.venv\Scripts\Activate.ps1
```

Kontrola — ma wypisać ścieżkę do `.venv` i hasło widziane przez suitę:

```powershell
(Get-Command python).Source
python -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); print('TEST_PASSWORD:', bool(os.environ.get('TEST_PASSWORD')))"
```

Jeśli wolisz nie trzymać haseł w pliku, nadal działa eksport — i **ma pierwszeństwo** nad `.env`:

```powershell
$env:TEST_PASSWORD = 'Pass123!'
$env:TEST_ADMIN_PASSWORD = 'Admin123!'
```

### Co gdzie wpisywać

**`.env`** — jak testy mają się zachować **u Ciebie na maszynie**.
**`config/environments.json`** — **gdzie** stoi aplikacja i **jakie konta** ma.

> Reguła: jeśli kolega z zespołu ma mieć to **tak samo** → `environments.json`.
> Jeśli to Twoje lokalne ustawienie → `.env`. Oba pliki są gitignorowane; w repo siedzą
> ich szablony (`environments.example.json`, `.env.example`), więc "tak samo" znaczy
> "z tego samego szablonu", nie "z gita".

W `.env` możesz wpisać **co chcesz** — to zwykły plik zmiennych środowiskowych. Zamknięta jest
**wyłącznie** rodzina `FW_*`: te nazwy muszą odpowiadać polom `Settings`, bo wpisuje się je
z pamięci i literówka musi krzyczeć.

```bash
TEST_PASSWORD=Pass123!        # bez prefiksu FW_ -> dowolne, Settings tego nie widzi
JIRA_TOKEN=abc123             # Twoja własna zmienna — w porządku
FW_HEADLESS=true              # z prefiksem -> musi być jedną z gałek z tabeli w README
FW_MOJA_GALKA=x               # <- RuntimeError przy starcie: nieznana zmienna FW_*
```

W `environments.json` **pięć kluczy jest obowiązkowych** (`APP_URL`, `APP_VERSION`, `USER_EMAIL`,
`USER_NAME`, `USER_PASSWORD`), trzy `ADMIN_*` są opcjonalne.

> ⚠️ **Brakujący klucz krzyczy, nadmiarowy milczy.** `Environment` (`config/env_model.py`) ma
> dokładnie osiem pól i czyta każde **po nazwie**. Dopisanie `"TENANT": "acme"` przejdzie
> walidację i… przepadnie, bo nic tego nie czyta. Żeby nowy klucz działał, trzeba dodać pole
> i linię w `from_dict` w `config/env_model.py` — sama edycja JSON-a nic nie daje.

> ⚠️ **`APP_VERSION` musi się zgadzać co do znaku** — `"1.0"` albo `"2.0"`. To jedyne pole
> sterujące deselekcją, którego `from_dict` nie sprawdza merytorycznie (jest zwykłym `str`), a deselekcja wersji
> porównuje je dosłownie z `AppVersion`. Przy `"2"`, `"v2"` czy `"2.0 "` deselekcja
> **przestaje działać** i testy `v2` zostają wybrane. Przebieg NIE świeci jednak na
> zielono: fixture `settings` podaje tę samą wartość do `Settings(app_version=…)`,
> gdzie pole jest typowane, więc pydantic ją odrzuca i **każdy test sięgający tego
> fixture'a ERRORuje w setupie**. `UserWarning` przy kolekcji jest czytelną diagnozą
> przed tą kaskadą — nie ignoruj go po edycji tego pliku.

**Gdzie wychodzą literówki:**

| Pomyłka | Co się stanie |
|---|---|
| `FW_HEADLESSS=true` | `RuntimeError` przy starcie z nazwą zmiennej |
| `FW_HEADLESS=moze` | `ValidationError` — zły typ wartości |
| `APP_UR` zamiast `APP_URL` | `UsageError` na starcie sesji, kod 4 (…missing required keys: APP_URL) |
| `"APP_VERSION": "2"` zamiast `"2.0"` | `UserWarning` przy kolekcji z podaną wartością i listą dozwolonych, potem ERROR w setupie każdego testu (fixture `settings`) |
| `--env=literowka` | `UsageError` na starcie sesji, kod 4, z listą dostępnych środowisk — raz, zanim ruszy pierwszy test |
| `MOJA_ZMIENNA=x` w `.env` | nic — i słusznie, to nie konfiguracja frameworka |

Pełny opis: [README — Which file does what](README.md#which-file-does-what--the-practical-answer).

Jeśli wcześniej eksperymentowałeś z gałkami `FW_*`, zacznij czysto — one **nadpisują** wartości
domyślne i potrafią zmienić wynik przebiegu bez śladu w komendzie:

```powershell
Get-ChildItem Env:FW_* ; Remove-Item Env:\FW_* -ErrorAction SilentlyContinue
```

> Przebieg bez `TEST_PASSWORD` (ani w `.env`, ani w eksporcie) pomija **całą sesję**. Goły pytest
> kończy to kodem **0** — wygląda jak sukces, nie wykonawszy niczego — więc framework podmienia
> go na **4** (`USAGE_ERROR`) zawsze, gdy testy zostały zebrane, a żaden się nie wykonał, i
> wypisuje w logu powód. Ten sam kod co pre-flight SUT-a: czwórka znaczy „źle uruchomione”,
> jedynka „aplikacja zepsuta”. Na CI i tak nie polegaj na `.env` (jest gitignorowany, więc na
> runnerze go nie ma): dawaj każdemu krokowi własny blok `env:` i sprawdzaj obecność sekretu
> **przed** pytestem — guard jest siatką, nie zamiennikiem.

Aplikacja (obie wersje naraz, osobne okno):

```powershell
python mock_app/run_all.py
```

---

## 2. Szybka weryfikacja (KROK 1–3)

### KROK 1 — framework bez przeglądarki (~20 s)

Najszybszy sprawdzian, czy zmiany w kodzie są zdrowe. Nie potrzebuje ani przeglądarki, ani aplikacji:

```powershell
pytest -m framework
```

**Oczekiwane:** `727 passed, 1 skipped, 69 deselected` (liczba rośnie z każdym nowym testem frameworkowym).

> Jeśli tu coś padnie, nie ma sensu iść dalej — problem jest w konfiguracji, nie w testach e2e.

> Testy frameworkowe są **opt-in**: zwykły `pytest` ich nie uruchamia i wypisuje o tym linię
> w logu. To projekt, nie usterka — ale oznacza, że **CI potrzebuje osobnego kroku** na
> `-m framework`.

**Szukanie testów frameworkowych po frazie.** Samo `-k` **nie włącza** suity frameworkowej —
trzeba dołożyć drugi sygnał: marker albo ścieżkę.

```powershell
pytest -k timeout -m framework      # 14 testów — marker jako opt-in
pytest tests/unit -k timeout        # 12 testów — ścieżka jako opt-in
pytest -k timeout                   # 0 — samo -k nie wystarcza
```

> **Skąd różnica 14 vs 12.** Ścieżka `tests/unit` pomija strażników leżących bezpośrednio
> w `tests/` — tutaj dwa testy z `test_named_timeout_tiers.py` (`-k` dopasowuje też nazwę modułu). Marker `framework` obejmuje jedno i drugie,
> więc gdy nie masz pewności, gdzie test leży, użyj `-m framework`.

> Przy ścieżce `-m framework` jest zbędne: `pytest tests/unit` i `pytest tests/unit -m framework`
> zbierają tyle samo (679). Ścieżka sama w sobie jest opt-inem.

### KROK 2 — smoke v1

```powershell
pytest -m smoke --env=shopmock_v1
```

**Oczekiwane:** `11 passed, 1 failed` (12 zebranych z 797); po usunięciu kanarka — `12 passed`.

> ⚠️ Z **zasianym kanarkiem v1** ten przebieg daje **11 passed, 1 failed** — pada
> `test_customer_can_complete_checkout` z `Locator.inner_text: Timeout 5000ms`.
> Aplikacja jest sprawna, to celowy defekt. Zobacz sekcję 6.

### KROK 3 — smoke v2

```powershell
pytest -m smoke --env=shopmock_v2
```

**Oczekiwane:** `21 passed`. Kanarek v1 nie dotyka v2 (override v2 ma poprawny selektor),
a kanarek v2 ma marker `regression`, więc do smoke'a nie wchodzi. Obie widać dopiero na
pełnych przebiegach — sekcja 6.

### Podsumowanie

| Krok | Komenda | Oczekiwane |
|---|---|---|
| 1 | `pytest -m framework` | 727 passed, 1 skipped, 69 deselected |
| 2 | `pytest -m smoke --env=shopmock_v1` | 11 passed, 1 failed (kanarek v1) |
| 3 | `pytest -m smoke --env=shopmock_v2` | 21 passed |

> Pełne przebiegi obu wersji pokazują po jednej zasianej awarii — patrz sekcja 6.

---

## 3. Pełny przebieg v2 równolegle — dwufazowo

> Pełne v2 równolegle **musi** iść dwufazowo — testy `destructive` mutują wspólną bazę mocka
> i pod `-n` by się ścigały.

### Faza 1 — destructive, szeregowo

```powershell
pytest -m destructive --env=shopmock_v2
```

**Oczekiwane:** `27 passed`. Bez `-n` — to jest cały sens fazy 1.

### Faza 2 — reszta, 3 wątki

```powershell
pytest -m "not destructive" -n 3 --env=shopmock_v2
```

**Oczekiwane:** `41 passed, 1 failed` — 42 testy e2e rozłożone na 3 workery, a ta
jedna porażka to **zasiany kanarek v2** (`test_seeded_reviews_are_visible`), który ma marker
`regression`, więc wchodzi dopiero tutaj. Szczegóły w sekcji 6.

> Gdyby przewodnik obiecywał tu grubo ponad setkę: to była liczba sprzed przejścia testów
> frameworkowych na opt-in. Dziś `-m "not destructive"` **nie** wciąga suity frameworkowej —
> uruchamiasz ją osobno w KROKU 1.

### Czego się spodziewać

**1. Dwa raporty, nie jeden.** Każda faza tworzy własny folder `reports\run_<timestamp>_<env>\`.
Jeśli chcesz je złożyć w jeden raport Allure, wskaż obu przebiegom ten sam katalog:

```powershell
pytest -m destructive --env=shopmock_v2 --alluredir=reports/run_manual/allure
pytest -m "not destructive" -n 3 --env=shopmock_v2 --alluredir=reports/run_manual/allure
allure serve reports/run_manual/allure
```

**2. Logi.** Pod `-n` ślad odczytów jest automatycznie wyciszany (`FW_LOG_LOCATES`), a każdy worker
pisze własny `test_gw<N>.log` — przy 3 wątkach będzie `test.log` + `test_gw0..2.log`.

### Strażnik naiwnej równoległości

Gdybyś puścił testy `destructive` równolegle, framework sam o tym powie w sekcji
`warnings summary`:

```text
N @destructive test(s) selected under `-n 2` - they mutate shared SUT state
and WILL race under xdist ...
```

Liczba w komunikacie to **faktyczna selekcja**, nie cała suita. Przy zalecanej komendzie
dwufazowej ostrzeżenie milczy.

---

## 4. Rzeczy warte sprawdzenia

### 4.1. Artefakty Playwrighta w folderze przebiegu

Trace jest `retain-on-failure`, więc przy zielonym przebiegu go nie zobaczysz.
`--tracing on` zatrzymuje go też dla testów zielonych:

```powershell
pytest -k add_product_to_cart_shows_correct_subtotal --env=shopmock_v2 --tracing on
Get-ChildItem (Get-ChildItem reports\run_* -Directory | Sort-Object LastWriteTime | Select-Object -Last 1).FullName

# Trace Viewer:
python -m playwright show-trace reports/run_<timestamp>_shopmock_v2/playwright/.../trace.zip
```

**Oczekiwane:** `allure`, `report.html`, `test.log` oraz podkatalog `playwright\`.
Jeśli `playwright\` nie ma, przekierowanie `--output` do folderu przebiegu nie działa.

> Przy `FW_USE_BROWSER_PROFILE=true` **wszystkie trzy artefakty też powstają** — trace, wideo
> i natywny zrzut, w tym samym katalogu i pod tymi samymi nazwami co bez profilu. pytest-playwright
> nagrywa je tylko dla kontekstów, które sam tworzy, a trwały profil go omija, więc framework
> steruje jego rejestratorem ręcznie. Wideo wymaga dodatkowo własnego kopiowania: trwały kontekst
> nie ma osobnego obiektu `Browser`, więc jego zamknięcie kończy **proces** przeglądarki — a plik
> jest finalizowany dopiero w tym momencie, gdy nie ma już czym go pobrać.
>
> Zmierzone przy `--tracing on --video on --screenshot on`: `trace.zip` ~1,15 MB,
> `video.webm` ~280 KB, `test-finished-1.png` ~84 KB. Działa też pod `-n` — każdy worker ma własny
> profil i własny komplet artefaktów.

**Waga nagrań.** Rozdzielczość to jedyne pokrętło jakości, jakie daje Playwright — nie ma
bitrate'u, fps ani kodeka. Domyślnie wideo
dziedziczy rozmiar okna, ale ma własne zmienne, więc zmniejszysz je **bez** ruszania tego,
co widzą testy:

```powershell
$env:FW_VIDEO_WIDTH = '1280'; $env:FW_VIDEO_HEIGHT = '720'
```

> To rozdzielenie jest istotne: w trybie headless `FW_WINDOW_*` jest **jednocześnie viewportem**,
> więc obniżanie go dla oszczędności miejsca przesunęłoby breakpointy responsywne i zmieniło
> zakres tego, co suita faktycznie sprawdza. Obie zmienne trzeba ustawić razem albo wcale —
> połowa rozmiaru jest odrzucana przy starcie. Oszczędność zależy od treści, nie
> od liczby pikseli: VP8 dobrze pakuje statyczną stronę w każdym rozmiarze, a zmierzone wyniki
> wahały się od około połowy wagi do braku różnicy.

### 4.2. Wyjście awaryjne na układ płaski

Domyślnie artefakty jednego przebiegu lądują w jednym `reports\run_<timestamp>_<env>\`.
Dla skryptów adresujących artefakt **po nazwie** jest przełącznik:

```powershell
$env:FW_REPORT_PER_RUN_DIR = 'false'
pytest -m framework
Remove-Item Env:\FW_REPORT_PER_RUN_DIR
```

**Oczekiwane:** artefakty jako `reports\report_<timestamp>.html` i `reports\test_<timestamp>.log`,
bez nowego `run_*`.

### 4.3. Pełne przebiegi obu wersji

```powershell
pytest --env=shopmock_v1
pytest --env=shopmock_v2
```

**Oczekiwane:** v1 — `35 zebranych z 797`; v2 — `69 zebranych z 797`.
Różnica to testy oznaczone `v2`, deselekcjonowane na v1.

> **Każda wersja pokaże `1 failed`** — po jednym zasianym kanarku, i to innego rodzaju:
> v1 wywala się na timeoucie lokatora, v2 na `assert 3 == 2`. Szczegóły w sekcji 6.

### 4.4. Szybka awaria, gdy aplikacja nie działa

Warto zobaczyć raz, żeby rozpoznać ten komunikat później:

```powershell
# przy ZATRZYMANEJ aplikacji
pytest -m smoke --env=shopmock_v2
```

**Oczekiwane:** jedna czytelna linia `SUT is not answering on …` i kod wyjścia **4**,
zamiast dziesiątek czerwonych testów z `ERR_CONNECTION_REFUSED`.
`-m framework` jest tym nietknięte — nie potrzebuje aplikacji.

Sprawdź to również **pod `-n`**, bo to inna ścieżka kodu:

```powershell
# przy ZATRZYMANEJ aplikacji
pytest -m "not destructive" -n 4 --env=shopmock_v2
```

**Oczekiwane:** dokładnie to samo — kod **4** i ta sama linia.
`pytest.exit` jest bezpieczny tylko tam, gdzie pytest jest właścicielem procesu:
wywołany w workerze xdist ubija go w trakcie testu, a kontroler przewraca się
wtedy z kodem **3** i ścianą `INTERNALERROR`, nie pokazawszy komunikatu ani razu.
Dlatego przebieg równoległy sonduje aplikację **na kontrolerze**, zanim wystartuje
pierwszy worker. Gdybyś kiedyś zobaczył tu kod 3 zamiast 4 — sonda wróciła do
fixture'a i faza 2 z sekcji 3 znowu jest niezabezpieczona.

---

## 5. Sesje przeglądarki — FLOW A / B / C

### FLOW A — profil Chrome

**A1. Czysty start**

```powershell
Remove-Item -Recurse -Force .browser-profile* -ErrorAction SilentlyContinue
$env:FW_USE_BROWSER_PROFILE = 'true'
```

**A2. Zaloguj się RAZ, ręcznie**

```powershell
python check_session.py --env=shopmock_v2 --headed --pause
```

Otworzy się okno na katalogu. Zaloguj się (`customer@shopmock.io` / `Pass123!`)
i koniecznie zaznacz **„Remember me”**, potem Enter w konsoli.

> **To nie jest kosmetyka.** ShopMock bez „Remember me” wystawia ciasteczko sesyjne, które ginie
> razem z procesem przeglądarki — profil go nie przechowa i uznasz, że mechanizm nie działa.
> Z „Remember me” Flask-Login wystawia trwały `remember_token` i wtedy profil ma co zachować.

**A3. Dowód — nowy proces, żadnego logowania**

```powershell
python check_session.py --env=shopmock_v2
```

**Oczekiwane:**

```text
browser profile    : ...\.browser-profile-shopmock_v2
SIGNED IN as: John Doe
```

**A4. Kontrola przełącznika**

```powershell
Remove-Item Env:\FW_USE_BROWSER_PROFILE
python check_session.py --env=shopmock_v2
```

**Oczekiwane:** `ANONYMOUS` — czyli to naprawdę profil niesie sesję, a nie coś innego.

**A5. Testy nadal działają z profilem**

```powershell
$env:FW_USE_BROWSER_PROFILE = 'true'
pytest -m smoke --env=shopmock_v2
```

**Oczekiwane:** `21 passed`. Testy i tak się logują — to sprawdza, że profil niczego nie psuje.

**A6. Osobny profil na workera**

```powershell
pytest -m "not destructive" -n 2 --env=shopmock_v2
Get-ChildItem -Directory .browser-profile*
```

**Oczekiwane:** `.browser-profile-shopmock_v2-gw0` i `.browser-profile-shopmock_v2-gw1` obok `.browser-profile-shopmock_v2` (profil ma w nazwie środowisko z `--env`, a pod xdist dodatkowo workera).

```powershell
Remove-Item Env:\FW_USE_BROWSER_PROFILE
```

> Sufiks środowiska rozdziela przebiegi na **różnych** `--env` (v1 i v2 mogą iść naraz), a sufiks
> workera — workerów jednego przebiegu. Dwa niezależne przebiegi na **tym samym** `--env`
> (IDE + terminal) nadal trafią na ten sam katalog — rozdziel je przez `FW_USER_DATA_DIR`.
> Profil to jednak nie wszystko: oba przebiegi piszą do tej samej bazy mocka, więc ich testy
> `destructive` i tak by się ścigały. Jedna wersja aplikacji — jeden przebieg naraz.

> Przy trwałym profilu Chromium framework **kasuje pliki sesji** (`Current Session`,
> `Current Tabs`, `Sessions\`) i dopisuje preferencje wyciszające bąbelki „Zapisać hasło?”.
> Ciasteczka, Local Storage i zapamiętany wybór certyfikatu zostają nietknięte — dlatego
> sesja przeżywa, a okno „Przywrócić karty?” nie przechwytuje kliknięć.

### FLOW B — wstrzykiwanie sesji

**B1. Przechwyć sesję**

Najprościej tą samą sondą (profil musi być wyłączony):

```powershell
python check_session.py --env=shopmock_v2 --headed --pause
```

Zaloguj się — tu „Remember me” nie jest potrzebne, bo `storage_state` eksportuje się z żywego
kontekstu i zabiera też ciasteczka sesyjne. Enter → powstaje `auth.json`.

Wariant przez narzędzie Playwrighta, jeśli wolisz:

```powershell
python -m playwright codegen http://localhost:5002/login --save-storage=auth.json
```

**B2. Dowód wstrzyknięcia**

```powershell
$env:FW_USE_STORAGE_STATE = 'true'
python check_session.py --env=shopmock_v2
```

**Oczekiwane:**

```text
storage_state      : auth.json
SIGNED IN as: John Doe
```

**B3. Testy z wstrzykniętą sesją**

```powershell
pytest -m smoke --env=shopmock_v2
```

`21 passed`. Znów: to sprawdza brak kolizji, nie samo wstrzyknięcie — dowodem jest B2.

**B4. Kontrola przełącznika**

```powershell
Remove-Item Env:\FW_USE_STORAGE_STATE
python check_session.py --env=shopmock_v2
```

**Oczekiwane:** `ANONYMOUS`.

### FLOW C — wzorzec produkcyjny (sesja przechwycona raz → równolegle)

Odpowiedź na „chcę SSO, ale też `-n auto`”. Profilu nie da się dzielić między workerami,
przechwyconej sesji tak. Framework nie ma eksportu sesji **z profilu**: `--pause` zapisuje
`auth.json` tylko przy wyłączonym profilu, z kontekstu, w którym właśnie się zalogowałeś.

```powershell
# Faza 1 — przechwyć sesję RAZ (profil wyłączony), jak w B1
python check_session.py --env=shopmock_v2 --headed --pause      # zaloguj się, Enter -> auth.json

# Faza 2 — równolegle, bez konfliktów o profil
$env:FW_USE_STORAGE_STATE = 'true'
pytest -m "not destructive" -n auto --env=shopmock_v2
Remove-Item Env:\FW_USE_STORAGE_STATE
```

### Uwagi

- `auth.json` i `.browser-profile*/` są w `.gitignore` — **nigdy ich nie commituj**, to żywa sesja.
- Trzy mechanizmy uwierzytelniania (profil / `storage_state` / certyfikat klienta) są
  domyślnie wyłączone. Nie są ściśle wykluczające się: profil i certyfikat klienta
  **się składają** (`launch_persistent_context` przyjmuje `client_certificates`).
  Przy włączonym profilu
  `storage_state` jest pomijany — framework wypisuje o tym ostrzeżenie zamiast udawać,
  że zadziałał.
- Na realnym SUT z SSO liczy się kanał przeglądarki, bo tylko markowa przeglądarka czyta
  magazyn certyfikatów systemu — domyślny `FW_BROWSER_CHANNEL=chrome` już to zapewnia.
  Dochodzi zwykle tylko zniesienie wymogu hasła, którego SSO nie ma:

  ```powershell
  $env:FW_REQUIRE_AUTHENTICATION_DATA = 'false'
  ```

- Sonda bierze adres i wersję aplikacji z `config/environments.json` przez `--env` (domyślnie `shopmock_v1`), tak jak testy. Dla firmowej aplikacji dopisz jej wpis do tego pliku i podaj `--env`. `--url` nadpisuje tylko adres: wersja i katalog profilu (`.browser-profile-<env>`) dalej pochodzą z `--env`, więc z włączonym profilem sesja innej aplikacji trafiłaby do profilu ShopMocka:

  ```powershell
  python check_session.py --env=shopmock_v2
  python check_session.py --url https://app.example.com --headed
  ```

---

## 6. Zasiane defekty (kanarki)

W repo siedzą **dwa celowe defekty**, po jednym na wersję aplikacji. To **nie są błędy do
zgłoszenia** — istnieją po to, żeby nowa osoba zobaczyła oba kształty awarii UI już
pierwszego dnia, i żeby suita udowodniła, że nadal je łapie.

| Wersja | Gdzie | Który test pada | Jak wygląda awaria |
|---|---|---|---|
| **v1** | `pages/order_confirmation_page.py::_order_total` — selektor `#order-total_broken_intentionally`, a szablon renderuje `id="order-total"` | `test_checkout.py::test_customer_can_complete_checkout` | `Locator.inner_text: Timeout 5000ms exceeded` + call log z nazwą selektora |
| **v2** | `pages/versions/v2/product_page.py::get_review_count` — zwraca `count() + 1` | `test_v2_reviews.py::test_seeded_reviews_are_visible` | `assert 3 == 2` — zwykłe expected vs actual, bez timeoutu |

Spodziewane wyniki, dopóki tam są:

```powershell
pytest --env=shopmock_v1     # 34 passed, 1 failed
pytest --env=shopmock_v2     # 68 passed, 1 failed
pytest -m framework          # wszystkie passed, 1 skipped  (bez przeglądarki, nietknięte)
```

Znajdziesz oba przez `Select-String -Path pages\*.py,pages\versions\v2\*.py -Pattern _intentionally`
(albo `grep -rn "_intentionally" pages/`) — każdy ma przy sobie komentarz
wyjaśniający. Usuwa się je jednolinijkowo: przywrócić `#order-total` i skasować `+ 1`.

### Dlaczego dwie, i dlaczego różne

Prawie każda awaria UI ma jeden z tych dwóch kształtów, a diagnozuje się je inaczej:

- **Defekt selektora** pada **wewnątrz Playwrighta**. Traceback wchodzi w driver, a linią,
  która coś mówi, jest call log (`waiting for locator(...)`), nie asercja. Naprawia się
  porównaniem selektora z markupem.
- **Defekt asercji** pada **w Twoim teście**. Nie ma timeoutu ani ramki drivera — jest
  `assert 3 == 2`. Page object zadziałał, tylko zwrócił złą odpowiedź. Naprawia się
  kwestionowaniem logiki, nie lokatora.

Sięgnięcie po złą diagnozę to typowa strata czasu — dlatego są obie, a nie jedna.

### Dwie dodatkowe lekcje

**Kanarek v1 jest niewidoczny na v2.** `V2OrderConfirmationPage` nadpisuje `_order_total`
poprawnym `[data-testid='order-total']`, więc `--env=shopmock_v2` go nie odczuwa. Override
wersji **całkowicie maskuje** defekt w klasie bazowej — warto o tym wiedzieć, zanim ktoś
uzna, że „na v2 działa, więc page object jest w porządku”.

**Kanarek v2 jest niewidoczny dla asercji względnej.** `get_review_count` wołają dwa testy.
Ten z asercją bezwzględną (`== 2`) pada. Ten z asercją względną (`== count_before + 1`)
czyta tę samą zawyżoną liczbę po obu stronach, błąd się skraca i test **zostaje zielony**,
choć page object jest zepsuty. To konkretny argument za dokładnym licznikiem — i komentarz
przy `get_review_count` dokładnie to wyjaśnia.

Pełny opis: [README — Seeded defects](README.md#seeded-defects-teaching-canaries).
