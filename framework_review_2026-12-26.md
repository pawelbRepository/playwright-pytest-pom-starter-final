# Przegląd frameworka testowego, 2026-12-26

- **Oceniany commit:** `cf7a47b` (gałąź `main`). **Zakres:** całość, według
  `framework_review_prompt.md`.
- **Wykonawca:** Claude Code (model AI) z pomocą kilkunastu subagentów. „Ja” oznacza sesję
  główną, która sama powtórzyła wszystkie problemy krytyczne i wysokie.
- Wszystkie próby wykonano na kopiach. W repozytorium nic nie naprawiano.

## 1. Werdykt

**Na tym frameworku można budować, ale jeszcze nie można ślepo ufać zielonemu wynikowi.**
Konstrukcja jest solidna. W kilku ważnych miejscach test przechodzi jednak, choć aplikacja
jest zepsuta. Osobny kłopot: strażnicy (testy pilnujące reguł kodu) przepuszczają typowe
błędy w nowych testach, a testy frameworka nie zauważają większości odłączonych mechanizmów
ochronnych.

**Najmocniejsze.** Podział na warstwy jest prawdziwy, a wynik końcowy powtarzalny: pełne
zestawy kończyły się tak samo na dwóch zestawach bibliotek, na świeżej i używanej bazie,
a v2 także w odwrotnej kolejności. Błędna konfiguracja kończy się od razu, z czytelnym
komunikatem. Przepis na nową stronę działa po dosłownym skopiowaniu.

**Najgroźniejsze.** Wprowadziłem do sklepu osiem poważnych błędów, między innymi panel
admina otwarty dla klientów, cudze zamówienia widoczne dla każdego i zamówienia bez pozycji.
**Testy, które powinny to zauważyć, zostały zielone: 62 z 62** w czterech próbach (P-01,
P-07, P-08). Po awarii framework zapisuje też hasło otwartym tekstem: w `trace.zip` każdego
nieudanego testu z logowaniem, a gdy nie uda się samo wpisanie hasła, także w konsoli, logu
i raportach (P-09, P-10).

**Od czego zacząć.** Siedem poprawek do godziny każda i jedna do dnia:

1. usunąć hasło z treści błędów i ustalić zasady dla plików trace (P-09, P-10),
2. wyjąć celowo zepsute miejsca ze zwykłego zestawu (P-05, P-17),
3. poprawić trzy testy, które są zielone także przy zepsutej funkcji (P-01),
4. traktować brak hasła admina jako błąd (P-06),
5. zamrozić wersje bibliotek (P-13),
6. `parse_money` ma zgłaszać błąd zamiast zgadywać (P-14),
7. po kliknięciu czekać na całą nową stronę, w limicie nawigacji (P-02, P-03).

Testy uprawnień i treści zamówienia (P-07, P-08) są w drugim kroku, bo to brakujące testy,
a nie wada mechanizmu. Dopóki ich nie ma, zielony wynik nic nie mówi o uprawnieniach ani
o zawartości zamówienia.

| | Ocena |
|---|:---:|
| **Ogólna (średnia ważona)** | **5,7** |
| A. Czy wynikom można wierzyć? | 5,3 |
| B. Czy da się na tym budować? | 5,8 |
| C. Czy da się z tym pracować na co dzień? | 6,4 |

Moje wrażenie jest lepsze niż 5,7. Kod jest staranny i konsekwentny, a autor sam opisał
wiele ograniczeń. Ocenę obniżają problemy, które nie dotyczą stylu, tylko zaufania:
fałszywie zielone wyniki, uprawnienia, pieniądze i hasła. Według przyjętej skali problem
krytyczny ogranicza ocenę aspektu do 4, a wysoki do 6. Aspekty 1, 4, 7, 8 i 11 dostały 5,
czyli mniej, niż pozwala ta granica, bo zespół trafi na opisane sytuacje w zwykłej pracy.

## 2. Tabela ocen

Skala: **9–10** próbowałem złamać i się nie udało, **7–8** można na tym polegać, **5–6** działa,
ale zawiedzie w realnej sytuacji, **3–4** trzeba przerobić przed użyciem, **1–2** szkodzi.
„Pewność” mówi, jak głęboko zbadano aspekt.

| # | Aspekt | Waga | Ocena | Pewność | Na czym opieram ocenę | Co dzieli od oceny wyżej |
|---|---|:---:|:---:|:---:|---|---|
| 1 | Wiarygodność przebiegu | ×2 | **5** | wysoka | Kody wyjścia w kilkunastu sytuacjach; P-04, P-05, P-06, P-17 | Zawieszona strona blokuje przebieg, brak hasła admina daje kod 0, celowo zepsuty test zasłania kwotę |
| 2 | Testy e2e: asercje, pokrycie, czytelność | ×2 | **4** | wysoka | Ponad 100 zepsuć aplikacji (rozdział 7); P-01, P-07, P-08, P-18 | Trzy testy są zielone także przy zepsutej funkcji; brak testów uprawnień i treści zamówienia |
| 3 | Izolacja i dane testowe | ×2 | **7** | wysoka | Baza świeża i używana, odwrotna kolejność, równolegle, powtórki; P-19, P-20, P-21 | Sprzątanie milczy, gdy test padł na innej stronie; dane rosną z każdym przebiegiem |
| 4 | Synchronizacja i stabilność | ×2 | **5** | wysoka | Aplikacja spowolniona na trzy sposoby; P-02, P-03, P-22 | Fałszywa zieleń na wolno rysującej się stronie; 5 s zamiast 30 s na nawigację |
| 5 | Architektura i warstwy | ×1 | **8** | średnia | Rzeczywisty graf importów, próby mechanizmu wersji; P-40 | Drobne zależności zwrotne; trzecia wersja aplikacji tylko prześledzona |
| 6 | Page objecty, komponenty, lokatory | ×1 | **6** | wysoka | 304 lokatory porównane z działającą aplikacją; P-14, P-23, P-24, P-25 | Ciche błędne kwoty; metody, które wracają jak po sukcesie |
| 7 | Strażnicy i testy frameworka | ×1 | **5** | wysoka | Ponad 100 naruszeń reguł, 78 prób odłączenia mechanizmów; P-11, P-12, P-29–P-31 | Większość odłączeń i typowe błędy początkujących przechodzą na zielono |
| 8 | Adopcja, CI i przenośność | ×2 | **5** | średnia | Instalacja od zera, przykład CI na czystym klonie, rozdział o adopcji wykonany dosłownie; P-13, P-15, P-16 | Instalacja, przykład CI i adopcja według opisu kończą się czerwonym wynikiem; Linux i inne przeglądarki niezbadane |
| 9 | Konfiguracja i uruchamianie | ×1 | **7** | wysoka | Ponad 20 błędnych konfiguracji; P-32, P-33, P-34 | Opcje ignorowane po cichu; kontrola startowa blokuje aplikacje z certyfikatem klienta |
| 10 | Diagnostyka awarii | ×1 | **7** | wysoka | Awarie w teście, fixture, logowaniu i sprzątaniu; P-26, P-27, P-28 | Nieudane logowanie prawie bez śladów w Allure; część dowodów znika |
| 11 | Dane wrażliwe | ×1 | **5** | wysoka | Własne hasło wyszukane we wszystkich plikach przebiegu; P-09, P-10, P-35 | Po awarii hasło w pięciu miejscach mimo zapewnień o maskowaniu |
| 12 | Dokumentacja | ×1 | **7** | wysoka | Około 900 twierdzeń porównanych z kodem: 63 rozbieżności, większość drobna; przepis na stronę działa; P-36, P-37 | Kilka nieprawdziwych twierdzeń dotyczy haseł i limitów czasu |
| 13 | Prostota i koszt utrzymania | ×1 | **6** | średnia | Zliczenia kodu, komentarzy i użyć; pomiar kosztu nagrywania; P-38, P-39 | `conftest.py` o wielu rolach; więcej opisu niż kodu; nagrywanie każdego zielonego testu |

## 3. Problemy

- **Ważność.** Krytyczny: fałszywy wynik, wyciek hasła lub utrata danych w typowym użyciu.
  Wysoki: to samo w sytuacji rzadszej albo zawodzący mechanizm ochronny. Średni: wprowadza
  w błąd lub kosztuje czas. Niski: bez wpływu na wynik.
- **Skąd wiadomo.** „Uruchomione”: skutek był widoczny w tym przeglądzie. „Prześledzone”:
  skutek wynika z przeczytanego kodu.
- **Nakład.** S: do godziny. M: do dnia. L: więcej.
- **Poprawki.** Na kopii wypróbowałem te z P-02, P-03 i P-09. Pozostałe są propozycjami.

| ID | Ważność | Aspekt | Miejsce | Skutek | Skąd wiadomo | Nakład |
|---|---|:---:|---|---|---|:---:|
| P-01 | **krytyczny** | 2 | `test_account.py:83`, `test_v2_catalog_filters.py:72`, `test_v2_wishlist.py:79` | Testy zielone, gdy klient widzi cudze zamówienia i cudzą listę życzeń albo sortowanie nie działa | uruchomione | S |
| P-02 | **wysoki** | 4 | `admin_products_page.py:155`, `cart_page.py:149` i ok. 16 innych | Na wolno rysującej się stronie test usuwania przechodzi, choć nic nie usunięto | uruchomione | M |
| P-03 | **wysoki** | 4 | `core/base_page.py:240`, kliknięcia w `pages/` | Strona wolniejsza niż 5 s daje czerwony test przy sprawnej aplikacji | uruchomione | M |
| P-04 | **wysoki** | 1 | `pytest.ini:28`, `utils/screenshot.py:92` | Zawieszona strona blokuje cały przebieg na wiele minut | uruchomione | S |
| P-05 | **wysoki** | 1 | `order_confirmation_page.py:66` | Celowo zepsuty test zasłania jedyną kontrolę sumy zamówienia w v1 | uruchomione | S |
| P-06 | **wysoki** | 1 | `tests/conftest.py:1760` | Bez hasła admina znikają 22 z 69 testów v2, a kod wyjścia to 0 | uruchomione | S |
| P-07 | **wysoki** | 2 | `tests/e2e/` | Otwarty panel admina, cudzy koszyk i cudze potwierdzenie przechodzą niezauważone | uruchomione | M |
| P-08 | **wysoki** | 2 | `tests/e2e/test_checkout.py` | Zamówienie bez pozycji i adresu oraz błędna suma koszyka przechodzą niezauważone | uruchomione | M |
| P-09 | **wysoki** | 11 | `tests/conftest.py:2459`, `action_logging.py:575` | Hasło w konsoli, logu, HTML i Allure, gdy nie uda się jego wpisanie | uruchomione | S |
| P-10 | **wysoki** | 11 | `pytest.ini:28`, decyzja 22 | Hasło w `trace.zip` każdego nieudanego testu z logowaniem | uruchomione | S/M |
| P-11 | **wysoki** | 7 | `tests/unit/`, `tests/conftest.py` | Większość odłączonych mechanizmów ochronnych nie psuje żadnego testu frameworka | uruchomione | M |
| P-12 | **wysoki** | 7 | `test_assertion_strength.py:67`, `test_layer_contract.py:149` | Strażnicy przepuszczają `assert True`, `page.click("#x")` i `time.sleep()` | uruchomione | M |
| P-13 | **wysoki** | 8 | `requirements.txt`, `pyproject.toml` | Świeża instalacja: 3 czerwone testy frameworka, skrypt przed commitem odmawia | uruchomione | S |
| P-14 | **wysoki** | 6 | `utils/money.py:35` | `$1,234.50` odczytane jako `234.50`, bez błędu | uruchomione | S |
| P-15 | średni | 8 | `CONTRIBUTING.md`, rozdział 11 | Po adopcji według opisu 6 czerwonych testów i linki do cudzego repozytorium | uruchomione | S |
| P-16 | średni | 8 | `README.md`, „CI hints” | Przykład CI nie rusza na czystej maszynie; testy frameworka się nie wykonają | uruchomione, kolejność kroków prześledzona | S |
| P-17 | średni | 1 | `test_v2_reviews.py:68`, `versions/v2/product_page.py:154` | Na świeżej bazie test pada, a powtórka to ukrywa | uruchomione | S |
| P-18 | średni | 2 | `tests/e2e/` | Pozostałe luki: formularz produktu, błędne dane w zakupie, treść opinii, eksport | uruchomione | M |
| P-19 | średni | 3 | `test_admin_products.py`, `test_v2_admin_categories.py` | Sprzątanie nic nie robi, gdy test padł na innej stronie | uruchomione | S |
| P-20 | średni | 3 | `admin_orders_page.py:97, 117`, `admin_users_page.py:71` | Testy zwalniają z każdym przebiegiem na tej samej bazie | uruchomione | S |
| P-21 | średni | 3 | `tests/conftest.py:567` | Ostrzeżenie o braku `destructive` nie zna częstych nazw | uruchomione | S |
| P-22 | średni | 4 | `tests/e2e/test_checkout.py` | Dwa testy czytają stan strony, zanim się załaduje | uruchomione | S |
| P-23 | średni | 6 | `cart_page.py:138, 149`, `product_page.py:109` | Akcja zablokowana przez przeglądarkę wraca jak udana | uruchomione | M |
| P-24 | średni | 6 | `cart_page.py:232`, `base_page.py:603, 630` | Dwie metody nie działają tak, jak wskazuje ich nazwa lub przykład | uruchomione | S |
| P-25 | średni | 6 | `admin_products_page.py:155`, decyzja 12 | Test nie zauważy, że zniknęło pytanie przed usunięciem | uruchomione | S |
| P-26 | średni | 10 | `tests/conftest.py:529`, `login_page.py:66` | Po nieudanym logowaniu w Allure zostaje tylko log, a komunikat nie podaje przyczyny | uruchomione | S |
| P-27 | średni | 10 | `pytest.ini:31`, `tests/conftest.py:1224` | Powtórka lub następny przebieg kasuje trace właściwej awarii | uruchomione | S |
| P-28 | średni | 10 | `admin_product_form_page.py:126`, `cart_page.py:173` | Mylące komunikaty: 30 s bez powodu, wina zrzucona na selektory | uruchomione | S |
| P-29 | średni | 7 | `pages/versions/__init__.py` | Zapomniany `@version_page` to tylko ostrzeżenie, literówka w nadpisaniu nie daje nic | uruchomione | S |
| P-30 | średni | 7 | `tests/test_*.py` | Pozostałe luki strażników; testy spoza `tests/e2e` omijają większość reguł | uruchomione | M |
| P-31 | średni | 7 | `.cursor/hooks/`, `scripts/pre-commit-checklist.sh` | Hook bez testów; skrypt sprawdza katalog roboczy, a nie zatwierdzane zmiany | uruchomione | S |
| P-32 | średni | 9 | `tests/conftest.py:1376` | Kontrola startowa odrzuca wolną aplikację i aplikację z certyfikatem klienta | uruchomione | S |
| P-33 | średni | 9 | `tests/conftest.py:1224, 1836, 1907` | `--output` ignorowane, `--device` nie zmienia rozmiaru ekranu, kilka `--browser` dostaje ustawienia pierwszej | uruchomione | S |
| P-34 | średni | 9 | `browser_manager.py:473`, `auth_workflow.py` | Gotowa sesja (`FW_USE_STORAGE_STATE`) nie działa z testami klienta | uruchomione | S |
| P-35 | średni | 11 | `tests/conftest.py:2433` | Dane osobowe w logu mimo `FW_MASK_PERSONAL_DATA=true` | uruchomione | S |
| P-36 | średni | 12 | README, `INTENTIONAL_DECISIONS.shared.md` | Nieprawdziwe twierdzenia o ważnych mechanizmach | uruchomione | S |
| P-37 | średni | 12 | `CONTRIBUTING.md`, `test-cases/` | Sprzeczne zalecenia i przykład, którego skrypt przed commitem nie przepuści | uruchomione | S |
| P-38 | średni | 13 | `pytest.ini:28, 30`, decyzja 31 | Samo wideo wydłuża zielony przebieg o około jedną trzecią, wideo z trace o około 85% | uruchomione | S |
| P-39 | średni | 13 | `tests/conftest.py`, `infrastructure/` | Duży koszt zmiany i zależność od prywatnych części bibliotek | prześledzone | L |
| P-40 | niski | 5 | `page_factory.py`, `checkout_workflow.py:52` | `create(version=)` nie przekazuje wersji komponentom; trzecia wersja aplikacji pójdzie ścieżką v1; `config` i `core` importują się nawzajem | uruchomione / prześledzone | S |
| P-41 | niski | 6 | `product_page.py`, `cart_page.py` | SKU ucięte na spacji; kupon przeżywa czyszczenie koszyka; ok. 16 metod stron bez wywołań w testach | uruchomione | S |
| P-42 | niski | 7 | `utils/`, `tests/` | `parse_money` i `is_token_in_text` bez testów; fałszywe alarmy strażników; brak konfiguracji lintera i typów | uruchomione | S |
| P-43 | niski | 8 | `mock_app/run_all.py`, `pyproject.toml` | Na Windows przerwanie rzuca wyjątek; zbudowany pakiet nie zawiera plików konfiguracyjnych | uruchomione | S |
| P-44 | niski | 9 | `config/env_model.py`, `tests/conftest.py` | Zły `APP_VERSION`, brak przeglądarki lub `auth.json`: błąd w każdym teście zamiast jednego na starcie | uruchomione | S |
| P-45 | niski | 9 | `config/settings.py`, `check_session.py` | Przyjmowane: limit `nan` i wszystkie limity w milisekundach; `.env` z BOM gubi pierwszą zmienną; `check_session.py` myli awarię z brakiem sesji | uruchomione | S |
| P-46 | niski | 10 | `action_logging.py`, `tests/conftest.py:1268` | `press_sequentially` i `clear` bez śladu w logu; `xfail` pokazany jako `SKIPPED`; trace jako miejsce wywołania podaje `action_logging.py`, a nie page object | uruchomione | S |
| P-47 | niski | 11 | `utils/secret.py`, `.gitignore` | `f"{haslo:>10}"` wypisuje hasło; tokeny w adresach URL trafiają do logu; `*.pfx`, `*.pem` i `.env.local` nieignorowane | uruchomione | S |
| P-48 | niski | 12 | README, `CONTRIBUTING.md` i inne | Drobne niezgodności liczb, nazw i komunikatów; lista w załączniku | uruchomione | S |

### Krytyczny

> **P-01 · krytyczny · aspekt 2** · testy zielone także wtedy, gdy funkcja nie działa
>
> **Co się dzieje.** Trzy testy deklarują ochronę, której przy obecnych danych nie dają:
> - `test_orders_list_shows_seeded_order` ma wykryć, że klient widzi cudze zamówienia.
>   Sprawdza, czy pierwsze zamówienie należy do Johna, a w bazie wszystkie należą do Johna.
> - `test_can_sort_by_price_descending` patrzy tylko na pierwszy produkt. Najdroższy
>   `27" Monitor` jest też pierwszy w sortowaniu domyślnym, po nazwie.
> - `test_wishlist_survives_logout_login` ma według komentarza wykryć odczyt cudzej listy
>   życzeń. Nikt poza Johnem nie ma na niej produktów.
>
> **Skąd wiadomo (uruchomione).** Usunąłem filtr klienta z zamówień i listy życzeń,
> a sortowanie po cenie zamieniłem na sortowanie po nazwie. Wszystkie trzy testy przeszły.
> Jane widziała 6 zamówień Johna i ani jednego własnego.
>
> **Poprawka.** Zalogować świeżo zarejestrowanego klienta i wymagać pustej historii.
> Porównać dwa pierwsze produkty zamiast jednego. Dla listy życzeń zautomatyzować
> `SM-TC-010`. Nakład S. Naprawę potwierdzą te same trzy zepsucia: testy mają być czerwone.

### Wysokie

> **P-02 · wysoki · aspekt 4** · odczyt strony, która jeszcze się rysuje
>
> **Co się dzieje.** Po akcji, która wraca na ten sam adres (usuń, zmień ilość, filtruj,
> zapisz profil, zablokuj), metoda czeka tylko na nagłówek. Był on widoczny już przed
> kliknięciem. Jeżeli tabela dorysuje się chwilę później, następny odczyt widzi pustą stronę
> i mówi „nie ma takiego wiersza”. Tak działa około 18 metod: wszystkie, które po `click()`
> czekają na `expect(self._title).to_be_visible()` lub podobny stały element.
>
> **Skąd wiadomo (uruchomione).** Zepsułem usuwanie produktu tak, że aplikacja niczego nie
> usuwa. Przy zwykłej odpowiedzi `test_admin_can_delete_product` słusznie padł. Gdy tabela
> pojawiała się 2 s po nagłówku, **ten sam test przeszedł**, a produkt został w bazie. Bez
> sztucznego opóźnienia zdarza się to przy około 1500 wierszach.
>
> **Autor zna to ryzyko.** Komentarz w `click_delete_for` i decyzja 4 wymieniają te miejsca
> i wskazują `expect_navigation()`, ale dopiero na wypadek zmiany w Playwrighcie. Nowe jest
> to, że fałszywie zielony wynik zdarza się już dziś.
>
> **Poprawka (wypróbowana).** Wprowadzić to zabezpieczenie teraz, jako wspólną metodę
> w `BasePage`. Naprawia ona także P-03:
> ```python
> def _click_and_load(self, locator):
>     with self._page.expect_navigation():      # cały dokument, limit nawigacji 30 s
>         locator.click(no_wait_after=True)
> ```
> Wpiąłem ją na kopii w trzech miejscach (usuwanie, zmiana ilości, przejście do koszyka).
> Niedziałające usuwanie zostało wykryte także na wolnej stronie, koszyk odpowiadający po 7 s
> przeszedł, a na sprawnej aplikacji 12 z 12 testów jest zielonych. Playwright zapowiada, że
> `no_wait_after=True` stanie się zachowaniem domyślnym, więc ten zapis przetrwa tę zmianę.
> Gdy strona wysyła formularz przez `fetch`, nawigacji nie ma: trzeba czekać na nową wartość
> na ekranie, tak jak `V2AdminOrderDetailPage.transition_to`. Nakład M.

> **P-03 · wysoki · aspekt 4** · 5 s zamiast 30 s na nawigację po kliknięciu
>
> **Co się dzieje.** `click()` sam czeka na stronę, którą otwiera, ale w limicie akcji
> (`FW_DEFAULT_TIMEOUT`, 5 s). README obiecuje 30 s dla każdej nawigacji. Komunikat
> `Locator.click: Timeout 5000ms` sugeruje brak przycisku, choć kliknięcie się udało. Przy
> formularzu serwer zdążył już wykonać akcję, więc powtórka robi ją drugi raz.
>
> **Skąd wiadomo (uruchomione).** Koszyk odpowiadający po 7 s: test pada po 5 s.
> `FW_PAGE_LOAD_TIMEOUT=60` nic nie zmienia. To samo zdarzyło się kilka razy na niezmienionej
> aplikacji, gdy laptop był obciążony.
>
> **Poprawka (wypróbowana).** Metoda z P-02 i poprawiony opis limitów w README oraz
> decyzji 27. Potwierdzi to próba z koszykiem odpowiadającym po 7 s.

> **P-04 · wysoki · aspekt 1** · zawieszona strona blokuje przebieg
>
> **Co się dzieje.** Gdy skrypt na stronie wpadnie w pętlę, limit 5 s nie działa, bo
> domyślnie włączony trace próbuje zrobić zrzut strony. Po awarii podobnie blokuje się
> `page.content()` w hooku raportującym. Nic nie ogranicza czasu całego testu, więc
> pozostałe testy czekają, aż zawieszony się skończy.
>
> **Skąd wiadomo (uruchomione).** To samo kliknięcie w zawieszoną stronę: bez trace błąd po
> 5,5 s, z trace po 40 s nadal blokada. W pełnym frameworku jeden test wisiał 614 sekund,
> aż przeglądarka sama zamknęła stronę.
>
> **Poprawka.** Dodać `pytest-timeout` z limitem na test i nie wołać `page.content()`, gdy nie
> udał się zrzut ekranu. Na Windows ta wtyczka kończy po limicie cały proces: przebieg się nie
> zawiesi, ale dalsze testy się nie wykonają, więc warto sprawdzić ją z opcją `-n`. Nakład S.
> Potwierdzi to strona z pętlą `while(true){}`.

> **P-05 · wysoki · aspekt 1** · celowo zepsuty test zasłania prawdziwy błąd
>
> **Co się dzieje.** `test_customer_can_complete_checkout` jest w v1 jedyną kontrolą sumy
> zamówienia i cyfr karty. Zawsze pada wcześniej, na celowo zepsutym selektorze, więc
> prawdziwy błąd kwoty wygląda jak stan normalny. Oba celowe defekty sprawiają też, że pełny
> przebieg nigdy nie jest zielony i nie nadaje się na bramkę przed scaleniem.
>
> **Skąd wiadomo (uruchomione).** Podwoiłem sumę każdego zamówienia: `1 failed, 8 passed`
> i ten sam komunikat co zawsze. Po naprawie selektora test od razu wykrył błąd:
> `99.96 == 49.98`.
>
> **Poprawka.** Naprawić oba page objecty: selektor `#order-total` i `get_review_count()` bez
> `+ 1`. Pokaz awarii przenieść do osobnych testów z własnym znacznikiem, domyślnie
> odfiltrowanych, które używają podklasy strony z celowym błędem. Zmienić oczekiwane wyniki
> w README. Nakład S. Usuwa to także P-17. Potwierdzi to podwojona suma: test czerwony.

> **P-07 · wysoki · aspekt 2** · uprawnienia
>
> **Co się dzieje.** Z całego panelu admina sprawdzana jest jedna strona, `/admin/products`.
> Z cudzych danych tylko szczegóły zamówienia.
>
> **Skąd wiadomo (uruchomione).** Otworzyłem dla klientów 12 z 13 tras admina: 21 z 21 testów
> admina zielonych, a Jane zablokowała Johna i usunęła produkt. W drugiej próbie Jane
> obejrzała potwierdzenie zamówienia Johna i zmieniła liczbę sztuk w jego koszyku: 27 z 27
> testów zielonych.
>
> **Poprawka.** Jeden test parametryzowany po wszystkich trasach admina (odczyt i zapis,
> klient i niezalogowany) oraz drugi po cudzych zasobach. Nakład M. Potwierdzi to ta sama
> próba: testy mają być czerwone.

> **P-08 · wysoki · aspekt 2** · treść zamówienia i suma koszyka
>
> **Co się dzieje.** Testy zakupu czytają numer, status, sumę i cyfry karty. Nikt nie sprawdza
> pozycji, liczby sztuk, adresu ani sposobu dostawy. Żaden test nie ma w koszyku dwóch różnych
> produktów.
>
> **Skąd wiadomo (uruchomione).** Zamówienie bez pozycji, z pustym adresem i zawsze standardową
> dostawą: 14 z 14 testów zielonych. Suma liczona tylko z pierwszej pozycji: koszyk z monitorem
> za 279,50 pokazywał 49,98, a testy przeszły.
>
> **Poprawka.** Jeden zakup dwóch różnych produktów i porównanie pozycji, ilości, adresu
> i sumy na stronie zamówienia. Część metod odczytu już jest, na przykład
> `get_shipping_summary`. Nakład M. Potwierdzi to zamówienie bez pozycji: test czerwony.

> **P-09 · wysoki · aspekt 11** · hasło w logach i raportach
>
> **Co się dzieje.** Gdy nie uda się wpisać hasła (pole zasłonięte, wyłączone, wolna strona),
> Playwright umieszcza je w treści błędu: `fill("<hasło>")`. Framework maskuje tylko własną
> linię logu, a treść błędu zapisuje w całości. Przykład CI z README wysyła katalog Allure
> jako artefakt, a konsolę CI widzi zwykle cały zespół. Ważność jest wysoka, a nie krytyczna,
> bo wyciek wymaga nieudanego wpisania hasła, czyli sytuacji rzadszej niż zwykła awaria.
>
> **Skąd wiadomo (uruchomione).** Własne hasło testowe znalazło się w konsoli, `test.log`,
> `report.html`, wyniku Allure i `trace.zip`. Oba ustawienia maskowania
> (`FW_LOG_LOCATE_VALUES=false`, `FW_MASK_PERSONAL_DATA=true`) nic nie zmieniły. Decyzja 22
> zapewnia, że hasło nie trafia do żadnego kanału czytelnego dla człowieka.
>
> **Poprawka (wypróbowana).** W nakładce na `fill()` i `type()` zamienić wpisywaną wartość na
> `****` w treści wyjątku (`exc.args` i `exc._message`), zanim ktokolwiek ją zapisze. Hasło
> zniknęło z konsoli, logu, HTML i Allure, a 727 testów frameworka nadal przechodzi. Przy
> `FW_LOG_ACTIONS=false` nakładki nie ma, więc wtedy trzeba to samo zrobić w hooku
> raportującym. Nakład S.

> **P-10 · wysoki · aspekt 11** · hasło w `trace.zip`
>
> **Co się dzieje.** Trace zapisuje wpisane wartości i treść żądania logowania. Zostaje po
> każdej awarii, więc wystarczy zwykły nieudany test. To także plik, który najłatwiej przesłać
> komuś do analizy. Dokumentacja ostrzega o tym tylko przy trwałym profilu przeglądarki.
>
> **Skąd wiadomo (uruchomione).** Przeszukałem ślady zwykłych awarii z pierwszych przebiegów:
> hasło jest w `trace.trace` (4 razy) i w `trace.network`.
>
> **Poprawka.** Od razu: opisać to w README i decyzji 22, nie publikować katalogu
> `playwright/`, używać kont tylko do testów (S). Docelowo: logować się przed włączeniem
> nagrywania albo z gotowej sesji (M; wymaga naprawy P-34). Potwierdzi to wyszukanie własnego
> hasła w plikach przebiegu.

> **P-11 · wysoki · aspekt 7** · testy frameworka nie widzą odłączonych mechanizmów
>
> **Co się dzieje.** Testy jednostkowe wołają funkcje bezpośrednio. Rzadko sprawdzają, czy
> `conftest.py` w ogóle ich używa. Można więc usunąć wywołanie i zobaczyć 727 zielonych.
>
> **Skąd wiadomo (uruchomione).** Odłączyłem naraz 10 mechanizmów i wynik się nie zmienił:
> `727 passed`. W `tests/conftest.py`:
> - 227: kontrola literówek w `FW_*`, 289: log asercji `expect`,
> - 840: odfiltrowanie testów v2 na v1, 1824: przekazanie wersji aplikacji do ustawień,
> - 1746: bramka hasła klienta, 1889: limit czasu asercji,
> - 2312: zbieranie konsoli, 2361: czyszczenie koszyka, 2479: zrzut ekranu po awarii,
>
> oraz grosze w `parse_money`. Agenci dołożyli między innymi wyłączenie maskowania hasła
> w `Environment`, także bez reakcji. W trzech niezależnych seriach wykryto 22 z 68 zmian.
>
> **Poprawka.** Kilka testów, które uruchamiają prawdziwy `conftest.py` w podprocesie
> (`pytester`) i sprawdzają kod wyjścia oraz pliki. Zacząć od maskowania, literówek i zrzutów.
> Nakład M. Potwierdzi to każde z powyższych odłączeń, robione osobno: wynik ma być czerwony.

> **P-12 · wysoki · aspekt 7** · strażnicy przepuszczają najczęstsze błędy
>
> **Co się dzieje.** Strażnicy wykrywają naruszenia zapisane tak jak w dokumentacji. Nie widzą
> tego, co najczęściej pisze osoba ucząca się Playwrighta: `page.click("#x")`,
> `page.fill(...)`, `page.inner_text(...)`, `time.sleep(3)`, `assert True`, samo
> `assert element.is_visible()`, asercja połknięta przez `except`.
>
> **Skąd wiadomo (uruchomione).** Plik z czterema takimi testami: 49 z 49 testów-strażników
> zielonych.
>
> **Poprawka.** Zakazać w `pages/`, `workflows/` i `tests/e2e/` metod akcji i odczytu
> wołanych wprost na `page` z selektorem (`page.click`, `page.fill`, `page.inner_text`,
> `page.wait_for_selector` i podobnych, ale nie `page.locator` i `page.get_by_*`) oraz
> `time.sleep`. W testach zakazać stałej jako asercji, `except AssertionError` i pojedynczej
> asercji `is_*`. Dziś ten ostatni zapis ma tylko jeden test,
> `test_v2_wizard_step_opened_out_of_order_returns_to_shipping`: trzeba go wzmocnić, na
> przykład o sprawdzenie adresu. Pozostałe reguły mogą ruszyć bez wyjątków. Nakład M.

> **P-13 · wysoki · aspekt 8** · świeża instalacja daje czerwony wynik
>
> **Co się dzieje.** Wersje bibliotek mają tylko zakresy, bez pliku z zamrożonymi wersjami.
> Kto instaluje framework dzisiaj, dostaje Playwright 1.66.1 i pytest-playwright 0.10.0 zamiast
> 1.62.0 i 0.9.0.
>
> **Skąd wiadomo (uruchomione).** Instalacja od zera według README: `3 failed, 724 passed`,
> a skrypt przed commitem kończy się odmową. Strażnicy zadziałali tu poprawnie: wykryli, że
> nowy Playwright wyłącza 7 dodatkowych funkcji Chromium, a pytest-playwright zmienił budowę
> swojej fixture. Testy e2e na nowych wersjach przechodzą: v1 34, v2 68.
>
> **Poprawka.** Dodać plik z zamrożonymi wersjami i instalować z niego, a raz w tygodniu
> uruchamiać osobne zadanie na najnowszych. Uzupełnić listę w `browser_manager.py` i dostosować
> dwa testy w `test_settings_knobs_units.py`. Nakład S. Potwierdzi to instalacja od zera:
> 727 zielonych.

P-06, P-14, P-25 i P-38 to świadome decyzje autora, dlatego opisuję je w rozdziale 4.

### Średnie

**P-15 · adopcja.** Wykonałem rozdział 11 dosłownie: własne dwie strony, workflow i test,
poprawieni strażnicy. Zostało **6 czerwonych testów frameworka** (689 zielonych), choć opis
mówi, że czerwony wynik nie powinien się pojawić. Mają wpisane na stałe strony i testy
ShopMock:
- `test_bare_return_detector_on_hand_written_methods` w `tests/test_readiness_contract.py`,
- `test_pii_reads_keep_their_masking_label` (3 przypadki) w `test_action_logging_units.py`,
- `test_named_mutation_is_recognised` (2 przypadki) w `test_destructive_heuristic_units.py`.

Link przypadków testowych (`conftest.py:307`) prowadzi do konkretnego repozytorium na GitHubie.
*Poprawka:* dane syntetyczne w tych trzech funkcjach i adres linku w ustawieniach.

**P-16 · przykład CI.** Na czystym klonie faza 1 kończy się kodem 4, bo przykład nie tworzy
`config/environments.json`, ignorowanego przez git. Faza 2 dla v2 jest zawsze czerwona przez
celowy defekt, więc następny krok, testy frameworka, się nie wykona. Repozytorium nie zawiera
żadnej konfiguracji CI. *Poprawka:* dodać krok kopiowania, testy frameworka przenieść na
początek i trzymać w repozytorium prawdziwy, uruchamiany plik.

**P-17 · test opinii.** `get_review_count()` zwraca 0 bez opinii, a przy opiniach liczbę o jeden
za dużą. Na świeżej bazie wychodzi `2 == 0 + 1`, a powtórka przechodzi, bo pierwsza próba
zostawiła opinię. README twierdzi, że ten test pozostaje zielony. Powtórki w ogóle nie
zostawiają śladu w kodzie wyjścia. *Poprawka:* razem z P-05; na końcu przebiegu wypisywać
testy, które przeszły dopiero za drugim razem.

**P-18 · pozostałe luki w pokryciu.** Bez reakcji testów przeszły: zgubiony stan magazynowy,
opis i ukrycie produktu, zakup bez danych karty, zła ocena i treść opinii, puste kolumny
w eksporcie CSV, kupon SAVE20 z innym procentem, pozostałe sortowania, dowolna zmiana statusu
zamówienia po stronie serwera, ponowne dodanie tego samego produktu. *Poprawka:* zacząć od
błędnych danych w zakupie i statusów, reszta przy okazji.

**P-19 · sprzątanie.** Finalizery testów tworzenia, edycji i usuwania pytają `has_product(sku)`
lub `has_category(slug)` na stronie, na której test akurat padł. Poza listą odpowiedź brzmi
„nie ma”, więc nic nie usuwają i nie zgłaszają błędu. Po takiej awarii produkt i kategoria
testowa zostały w bazie. *Poprawka:* w finalizerze najpierw otworzyć listę, tak jak robi to
`test_admin_created_product_visible_to_customer`.

**P-20 · rosnące dane.** Każdy przebieg v2 dodaje 8 zamówień, których nikt nie usuwa. Listy
admina czytają wiersz po wierszu, wbrew regule z decyzji 44. Ten sam test trwał 1 s przy
9 zamówieniach i około 45 s przy 300 (z domyślnym trace; bez niego 5 s), a na obciążonym
komputerze ponad 2 minuty. *Poprawka:* `all_inner_texts()`, jak na liście klienta, i reset bazy
na początku przebiegu. W `get_visible_customer_emails` zachować `named(..., "customer email")`,
bo od tej etykiety zależy maskowanie adresów i pilnuje jej test.

**P-21 · nazwy a `destructive`.** Ostrzeżenie nie reaguje na `ships`, `clear`, `buys`, `reset`,
`disable`, `saves` ani `upload`, za to pojawia się niepotrzebnie przy testach, które tylko
czytają dane. *Poprawka:* rozszerzyć listę, a docelowo wymagać jawnego znacznika od każdego
testu, który woła metodę zmieniającą dane.

**P-22 · odczyt zaraz po otwarciu.** Testy pustego koszyka i kroków zakupu wołają `open()`,
a potem od razu `is_page_loaded()`, które nie czeka. Pod obciążeniem jeden z nich padł
dwukrotnie. *Poprawka:* wywołać `wait_until_loaded()` przed istniejącą asercją, a nie zamiast
niej. W teście kroków zakupu to jedyna asercja, a strażnik odrzuca testy bez asercji.

**P-23 · akcje, które się nie odbyły.** Formularze mają limity `min`, `max` i `step`. Przy
wartości spoza zakresu przeglądarka nie wysyła formularza, a `update_quantity()` i filtr cen
i tak wracają bez błędu. `get_row_quantity()` oddaje wtedy liczbę wpisaną przez test, a nie
zapisaną przez serwer. `click_add_to_cart()` robi to przy kolejnym dodaniu, gdy na stronie
został komunikat po poprzednim. *Poprawka:* przed kliknięciem sprawdzić poprawność formularza
(`form.checkValidity()`) i od razu zgłosić komunikat pola. Ilość czytać z atrybutu `value`,
który wysłał serwer.

**P-24 · metody niezgodne z opisem.** `V2CartPage.click_checkout()` jest odziedziczona po v1
i na v2 zawsze pada po 30 s. `switch_to_window(-1)` zaraz po kliknięciu, jak w przykładzie
w opisie `close_current_window_and_switch`, zostało na starej karcie w 6 na 6 prób.
*Poprawka:* nadpisanie zwracające krok dostawy oraz `expect_popup()` w przykładzie.

**P-26 · nieudane logowanie.** Złe hasło w fixture daje komunikat „Customer login did not land
on /catalog” i w Allure tylko załącznik `log`: bez zrzutu, HTML i konsoli. Test wołający
workflow wprost pada jeszcze dalej, na menu użytkownika. *Poprawka:* `login_as_customer`
zgłasza błąd z komunikatem ze strony, a hook szuka strony także w kontekście przeglądarki.

**P-27 · znikające ślady.** Powtórka nadpisuje `trace.zip` i wideo pierwszej, właściwej awarii.
Przy `FW_REPORT_PER_RUN_DIR=false` każdy następny przebieg, nawet bez przeglądarki, kasuje cały
katalog ze śladami, choć `RUNNING.md` mówi, że nic nie jest usuwane. *Poprawka:* numer próby
w nazwie katalogu i znacznik czasu także w płaskim układzie.

**P-28 · mylące komunikaty.** Odrzucony formularz produktu pada po 30 s bez podania powodu,
który widać na stronie. `clear_all_items()` na niedorysowanej stronie twierdzi, że zepsuty jest
selektor. *Poprawka:* czytnik błędów pól, jak na stronie zmiany hasła, i czekanie na wiersz
albo komunikat o pustej liście.

**P-29 · pomyłki w wersjach.** Klasa v2 bez dekoratora daje tylko ostrzeżenie, a błąd wychodzi
dopiero w przeglądarce, po 30 s. Skrypt przed commitem zatrzyma ją najwyżej wtedy, gdy zostaną
po niej nieużywane importy. Literówki w nazwie nadpisywanego gettera nie zgłasza nic, a usuniętego
importu `pages.versions` żaden test frameworka (zgłasza go skrypt przed commitem). *Poprawka:*
test, który wymaga rejestracji i sprawdza, czy nadpisywana nazwa istnieje w klasie bazowej.

**P-30 · pozostałe luki strażników.** Niewidoczne: limit czasu przez stałą lub działanie,
selektor w zmiennej, nawigator bez żadnego czekania, `CatalogPage(pw_page)`. Strona bez
`is_page_loaded()` daje tylko ostrzeżenie. Testy w innym katalogu niż `tests/e2e` omijają
większość reguł: asercje, znaczniki, lokatory i limity czasu. Plik położony wprost w `tests/`
jest uznawany za test frameworka, więc zwykły przebieg go pomija. *Poprawka:* najpierw zakres
katalogów i nawigator bez czekania.

**P-31 · hook i skrypt.** Hook edycji nie ma testów. Zmiana nazwy jednej funkcji pomocniczej
wyłączyła prawie wszystkie jego kontrole bez komunikatu. Skrypt przed commitem sprawdza pliki
w katalogu, a nie zatwierdzane: zepsuty plik przeszedł, bo kopia robocza była już poprawiona.
*Poprawka:* kilka testów hooka i sprawdzanie zawartości indeksu gita.

**P-32 · kontrola startowa.** Jedna próba i sztywne 3 s: aplikacja odpowiadająca po 4 s
zatrzymuje cały przebieg. Kontrola nie używa certyfikatu klienta, więc przy aplikacji, która go
wymaga, framework odmawia startu, choć przeglądarka wchodzi bez problemu. *Poprawka:*
ustawienie limitu, ponowienie i możliwość wyłączenia.

**P-33 · opcje wiersza poleceń.** W domyślnym układzie raportów `--output` jest po cichu
ignorowane. `--device="iPhone 13"` daje telefon o ekranie 1920×1080. Przy kilku `--browser`
wszystkie dostają ustawienia pierwszej. *Poprawka:* uszanować `--output`, a nieobsługiwane
kombinacje opcji odrzucać z czytelnym błędem.

**P-34 · gotowa sesja.** Z `FW_USE_STORAGE_STATE=true` testy klienta padają, bo workflow oczekuje
strony logowania, a zalogowany klient trafia do katalogu. Logowanie admina ma obsługę takiego
przypadku. Ścieżka do pliku liczy się od bieżącego katalogu, inaczej niż profil przeglądarki
i katalog pobierania. *Poprawka:* skopiować rozwiązanie z logowania admina.

**P-35 · dane osobowe.** Każda zielona asercja trafia do logu z porównywaną wartością. Przy
`FW_MASK_PERSONAL_DATA=true` „John Doe” nadal jest w `test.log`. *Poprawka:* powiązać te linie
z tym samym ustawieniem.

**P-36 · nieprawdziwe twierdzenia.** Najważniejsze: hasło nie trafia do żadnego czytelnego
kanału (P-09), 30 s na każdą nawigację (P-03), test opinii zawsze zielony (P-17), zielony
przebieg nie płaci za nagrywanie (P-38), nic nie kasuje śladów (P-27), obsługa okna nie zdąży
przy `onsubmit` (P-25). „Pinned by” w rejestrze często wskazuje sam kod, a nie test, który
pilnuje zachowania. *Poprawka:* poprawić przy naprawie tych problemów.

**P-37 · sprzeczne zalecenia.** `CONTRIBUTING.md` każe zapisywać selektory jako
`[data-testid='…']`, a rejestr decyzji woli `get_by_test_id`. Przykład `Breadcrumbs` nie
przechodzi pyflakes, więc skrypt przed commitem go odrzuci. Przypadki `SM-TC-005`, `007`, `012`
i `013` są oznaczone jako zautomatyzowane, choć test nie sprawdza części ich oczekiwanych
wyników. *Poprawka:* w obu dokumentach zostawić `[data-testid='…']`, bo tak wygląda cały kod;
w przykładzie dodać import `CatalogPage` pod `if TYPE_CHECKING:`; uzupełnić asercje.

**P-39 · koszt zmiany.** `conftest.py` ma 2709 linii i co najmniej osiem ról. W części wspólnej
(`core`, `infrastructure`, `config`, `utils`, `conftest.py`) na 2412 linii kodu przypada 3153
linii komentarzy i opisów. Testy frameworka mają 6905 linii kodu, a testy aplikacji 1421.
Główne dokumenty liczą ponad 60 tys. słów. Framework używa prywatnych części Playwrighta,
pytest i pytest-html 3.2.0. *Poprawka:* podzielić `conftest.py` na moduły, historię zmian
zostawić gitowi, usunąć nieużywane metody.

### Poza oceną: usterki samej aplikacji

Nie ma ich na liście znanych usterek w `mock_app/README.md`:

- Usunięcie produktu, który leży w koszyku klienta, daje temu klientowi błąd 500 na `/cart`
  i `/checkout`, a w v2 także na liście życzeń.
- Logowanie przekierowuje pod dowolny obcy adres podany w `?next=`.

## 4. Kwestionowane decyzje

> **P-06 · wysoki · aspekt 1** · brak hasła admina pomija testy (decyzje 23 i 36)
>
> **Uzasadnienie z dokumentacji.** Przebieg tylko z testami klienta ma działać bez hasła admina.
>
> **Kiedy nie wystarcza.** Gdy hasło zniknęło przez pomyłkę, na przykład po zmianie nazwy
> sekretu w CI. Logowania admina wymaga 12 z 35 testów v1 i 22 z 69 testów v2, w tym 10 z 21
> `smoke` (policzone po fixture `require_admin_credentials`). Zabezpieczenie z decyzji 36
> działa tylko wtedy, gdy pominięto wszystkie testy.
>
> **Skąd wiadomo (uruchomione).** Pięć testów, w tym dwa wymagające admina, przy pustym
> `TEST_ADMIN_PASSWORD`: `3 passed, 2 skipped`, kod 0.
>
> **Poprawka.** Jeżeli środowisko deklaruje `ADMIN_EMAIL`, a wybrano testy admina, brak hasła
> kończy przebieg kodem 4. Świadomą rezygnację wyraża wybór testów albo osobna flaga. Nakład S.

> **P-14 · wysoki · aspekt 6** · `parse_money` nie obsługuje separatora tysięcy
>
> **Uzasadnienie z dokumentacji.** Według opisu w `utils/money.py` ShopMock nie używa separatora,
> a kto go potrzebuje, poszerzy wyrażenie. Decyzja 10 dodaje, że wystarczy jedna zmiana
> w jednym miejscu.
>
> **Kiedy nie wystarcza.** Brak obsługi jest w porządku, cicha zła liczba nie. `$1,234.50` daje
> `234.50`, a `-$5.00` daje `5.00`. Porównanie `$1,234.50` z `$2,234.50` wyjdzie równe. Rozdział
> o adopcji każe zachować ten plik i nie ostrzega o separatorze.
>
> **Skąd wiadomo (uruchomione).** Wywołałem funkcję z tymi wartościami.
>
> **Poprawka.** Nadal znajdować kwotę w dłuższym tekście, ale zgłaszać `ValueError`, gdy tuż obok
> stoi cyfra, przecinek lub inny nieznany zapis. Odczyt rabatu w v2 (`-$5.00`,
> `WELCOME10 (-$5.00)`) działa dziś dzięki temu, że funkcja gubi minus, więc znak trzeba
> obsłużyć jawnie. Dodać testy jednostkowe. Nakład S.

> **P-25 · średni · aspekt 6** · podmiana `window.confirm` (decyzja 12)
>
> **Uzasadnienie z dokumentacji.** Przy `onsubmit` formularz zadziała, zanim obsługa okna zdąży
> odpowiedzieć.
>
> **Kiedy nie wystarcza.** To nieprawda w Playwright 1.62: `expect_dialog_accept` na tym samym
> przycisku zwróciło „Delete this product?” i usunęło produkt. Podmiana ukrywa za to regresję:
> po usunięciu pytania z szablonu test usuwania nadal przechodzi.
>
> **Poprawka.** Użyć `expect_dialog_accept` i wymagać niepustego komunikatu. Nakład S.

> **P-38 · średni · aspekt 13** · nagrywanie każdego testu (decyzja 31)
>
> **Uzasadnienie z dokumentacji.** Ślady zostają tylko po awarii, więc zielony przebieg nic nie
> kosztuje.
>
> **Kiedy nie wystarcza.** Zostają tylko po awarii, ale powstają zawsze. Te same trzy zielone
> testy trwały 39–46 s domyślnie, 31–34 s bez wideo i 21–25 s bez wideo i trace. W pełnym
> przebiegu v1 niemal wszystkie najdłuższe pomiary to zamykanie testów.
>
> **Poprawka.** Domyślnie `--video=off`, trace zostawić. Nakład S.

**Bez zastrzeżeń:** jedna powtórka, podział `destructive` / `parallel_safe`, zakaz asercji
w page objectach, testy frameworka uruchamiane osobno, `FW_ACCEPT_DOWNLOADS=false`.

## 5. Co działa dobrze

- **Powtarzalny wynik końcowy.** Pełne zestawy: v1 zawsze 34 zielone, v2 zawsze 68, plus po
  jednym celowo zepsutym. Tak samo na dwóch zestawach bibliotek, na świeżej i używanej bazie,
  a w v2 także w odwrotnej kolejności. Na świeżej bazie i pod dużym obciążeniem pojedyncze
  testy przechodziły dopiero za drugim razem (P-03, P-17).
- **Asercje tam, gdzie są.** Z 37 zepsuć wycelowanych w istniejące asercje wykryto 34,
  z czytelnym powodem. Brakuje scenariuszy, a nie jakości asercji.
- **Głośne błędy konfiguracji.** Literówka w `FW_*`, złe środowisko, wyłączona aplikacja, brak
  hasła klienta: jeden komunikat i kod 4, także przy przebiegu równoległym. Przebieg, w którym
  nic się nie wykonało, nie może być zielony.
- **Mechanizm wersji.** Te same testy działają na obu wersjach aplikacji. Nowa strona,
  nadpisanie v2, workflow i test skopiowane z `CONTRIBUTING.md` przeszły bez zmian.
- **Lokatory.** 304 lokatory porównane z działającymi stronami obu wersji: jedyny błędny to
  celowy defekt.
- **Log akcji.** Nazwa elementu, strona, miejsce wywołania, wynik i czas w jednej linii.
- **Strażnicy w podstawowym zakresie.** W 61 przypadkach z dokumentacji (naruszenia, dozwolone
  wyjątki i kod poprawny) zachowali się zgodnie z opisem, podając plik, linię i podpowiedź.
  Wykryli też zmiany w nowym Playwrighcie (P-13).
- **Testy odmowy.** Test zmiany hasła z błędnym hasłem bieżącym wpisuje jako nowe to samo hasło,
  które konto już ma. Jeżeli aplikacja błędnie przyjmie zmianę, konto i tak się nie zmieni.
- **Uczciwa dokumentacja ograniczeń.** Wiele słabych miejsc autor sam opisał przy kodzie.

## 6. Plan działania

### Najpierw: żeby zielony znaczył zielony, a hasło zostało w środku

| Co | ID | Nakład | Próba, która potwierdzi naprawę |
|---|---|:---:|---|
| Wyczyścić hasło z treści błędów | P-09 | S | Wyłączone pole hasła, własne hasło: zero trafień w plikach poza trace |
| Opisać hasła w trace i nie publikować tego katalogu | P-10 | S | Przegląd artefaktów z CI |
| Wyjąć celowe defekty ze zwykłego zestawu | P-05, P-17 | S | Podwojona suma v1 wykryta; v2 na świeżej bazie bez powtórek |
| Poprawić trzy testy zielone mimo zepsutej funkcji | P-01 | S | Trzy zepsucia z P-01 dają czerwony wynik |
| Brak hasła admina jako błąd | P-06 | S | Puste `TEST_ADMIN_PASSWORD` kończy się kodem 4 |
| Zamrozić wersje, uzupełnić listę w `browser_manager.py`, dostosować dwa testy | P-13 | S | Instalacja od zera: 727 zielonych |
| `parse_money` zgłasza błąd zamiast zgadywać | P-14 | S | `$1,234.50` daje `ValueError`, rabat v2 nadal czytany |
| Wspólna metoda klikania z czekaniem na dokument | P-02, P-03 | M | Niedziałające usuwanie wykryte na wolnej stronie; koszyk po 7 s przechodzi |

### Potem: zasięg testów i ochrona samego frameworka

| Co | ID | Nakład | Próba, która potwierdzi naprawę |
|---|---|:---:|---|
| Testy uprawnień i cudzych zasobów | P-07 | M | Otwarty panel admina daje czerwony wynik |
| Zakup dwóch produktów z porównaniem treści zamówienia | P-08 | M | Zamówienie bez pozycji daje czerwony wynik |
| Limit czasu na cały test | P-04 | S | Strona z pętlą skryptu kończy się po limicie |
| Testy podłączenia mechanizmów | P-11 | M | Każde z 10 odłączeń z P-11, osobno, daje czerwony wynik |
| Strażnicy najczęstszych błędów | P-12, P-30 | M | Plik z czterema złymi testami odrzucony |
| Prawdziwy plik CI i uzupełniony rozdział o adopcji | P-15, P-16 | S | Zielony przebieg na czystym klonie |
| Logowanie, ślady pierwszej próby, sprzątanie, komunikaty | P-19, P-23, P-26, P-27, P-28 | S–M | Sytuacje opisane przy problemach |
| Kontrola startowa, opcje, gotowa sesja | P-32, P-33, P-34 | S każde | Aplikacja po 4 s, `--output`, `FW_USE_STORAGE_STATE` |
| Domyślnie bez wideo | P-38 | S | Pomiar czasu przed i po |

### Przy okazji

P-18, P-20, P-21, P-22, P-24, P-25, P-29, P-31, P-35, P-36, P-37 i niskie. Podział
`conftest.py` (P-39) warto zrobić dopiero wtedy, gdy testy podłączenia z P-11 będą go chronić.

## 7. Próby i zakres

### Skąd pochodzą wyniki

Przegląd obejmuje moje próby oraz pracę kilkunastu agentów, każdego na własnej kopii:
porównanie dokumentacji z kodem, niezależne szukanie problemów w czterech obszarach i cztery
osobne przeglądy całości. Problemy krytyczne i wysokie powtórzyłem sam. Dwanaście średnich
(P-19–P-21, P-23, P-24, P-28–P-34) powtórzył niezależnie osobny agent, a P-15–P-17,
P-26, P-35 i P-38 ja.

### Uruchomione zestawy (niezmieniona aplikacja)

| Zestaw | Playwright | Baza | Wynik | Wyjaśnienie |
|---|---|---|---|---|
| `-m framework` | 1.62.0 | — | 727 zielonych, 1 pominięty | Pominięty dotyczy tylko systemów POSIX |
| `-m framework` | 1.66.1, świeża instalacja | — | 724 zielone, 3 czerwone, 1 pominięty | P-13 |
| e2e v1 | 1.62.0 | świeża | 34 zielone, 1 czerwony, 1 powtórka | Celowy defekt |
| e2e v2 | 1.62.0 | świeża | 68 zielonych, 1 czerwony, 2 powtórki | Celowy defekt i P-17 |
| e2e v1 | 1.66.1 | świeża | 34 zielone, 1 czerwony, 1 powtórka | Celowy defekt |
| e2e v2 | 1.66.1 | świeża | 68 zielonych, 1 czerwony, 2 powtórki | Celowy defekt i P-17 |
| e2e v1 | 1.62.0 | używana | 34 zielone, 1 czerwony, 1 powtórka | Celowy defekt |
| e2e v2, odwrotna kolejność, bez powtórek | 1.62.0 | używana | 68 zielonych, 1 czerwony | Celowy defekt |
| 12 testów koszyka, listy życzeń i blokady, 3 razy bez powtórek | 1.62.0 | używana | 36 z 36 | — |
| 2 testy na prawdziwym Chrome, bez okna | 1.62.0 | świeża | 2 z 2 | Domyślny kanał działa |

### Zepsucia aplikacji

Serie częściowo się pokrywają, więc liczb nie należy sumować w miarę pokrycia. „Podejrzane
miejsca” dobierano celowo tam, gdzie spodziewano się luki.

| Seria | Co zepsuto | Co uruchomiono | Wykryto |
|---|---|---|:---:|
| Moja, v2 | Zamówienia bez filtra klienta; 12 tras admina bez kontroli roli; zamówienie bez pozycji, adresu i metody dostawy | Konto i zakup (14), panel admina (21) | **0 z 3** |
| Moja, v2 | Sortowanie; cudza lista życzeń; cudzy koszyk; cudze potwierdzenie; suma z pierwszej pozycji | Filtry, lista życzeń, kupony (13), koszyk i zakup (14) | **0 z 5** |
| Moja, v1 | Podwojona suma zamówienia (wykryta po usunięciu celowego defektu) | Konto i zakup (9) | 0 z 1 |
| Moja, v1 | Usuwanie, które nic nie usuwa: szybka strona / wolno rysująca się strona | Test usuwania produktu | 1 z 1 / **0 z 1** |
| Agenci, miejsca z istniejącą asercją (cztery serie) | Rabat, blokada klienta, cudze zamówienie, ceny, ilości, zmiana hasła i inne. Niewykryte: sortowanie malejąco, kupon zostający po zamówieniu, ilość w zamówieniu | Testy danej funkcji lub pełny zestaw | 34 z 37 |
| Agenci, podejrzane miejsca (trzy serie: 13, 21 i 26) | Najważniejsze opisują P-01, P-07, P-08 i P-18 | Testy danej funkcji lub pełny zestaw | 0 z 60 |

### Naruszenia reguł i odłączone mechanizmy

| Seria | Próba | Wykryto |
|---|---|---|
| Agent | 61 przypadków z dokumentacji (naruszenia, wyjątki, kod poprawny) | wszystkie zgodnie z opisem |
| Moja | `assert True`, samo `is_visible()`, połknięta asercja, `page.click`, `time.sleep` | 0 z 5 |
| Moja | `CatalogPage(pw_page)` zamiast `CatalogPage(page)` | 0 z 1 |
| Agent | Słabe asercje w 25 zapisach, strażnik siły asercji | 4 z 25 |
| Agent | Inne zapisy reguł warstw, selektorów, limitów i czekania | 0 z 18 |
| Agent | 40 naruszeń, w tym wszystkie w postaci typowej | 12 z 40 |
| Moja | 10 mechanizmów odłączonych naraz | 0 z 10 |
| Agenci | Trzy serie odłączeń i zmian w mechanizmach | 11 z 32, 7 z 17, 4 z 19 |

### Pozostałe próby

| Próba | Wynik |
|---|---|
| Koszyk odpowiadający po 7 s | Pada po 5 s (P-03) |
| Strona z zapętlonym skryptem | Bez trace 5,5 s, z trace ponad 40 s (P-04) |
| Własne hasło, nieudane wpisanie, domyślnie i z maskowaniem | Hasło w 5 miejscach (P-09) |
| Złe hasło w fixture | W Allure tylko log (P-26) |
| Przykład CI na czystym klonie | Kod 4 (P-16) |
| Rozdział o adopcji wykonany dosłownie | 6 czerwonych, 689 zielonych, 4 pominięte (P-15) |
| Przepis: strona, nadpisanie v2, workflow, test | Działa bez zmian |
| Błędna konfiguracja, ponad 20 przypadków | Prawie wszystkie głośne, wyjątki w P-33, P-44 i P-45 |
| Skrypt przed commitem na świeżej instalacji | Odmowa na kroku 4 (P-13) |
| Certyfikat klienta z lokalnym serwerem TLS | Przeglądarka wchodzi, kontrola startowa odmawia (P-32) |
| Formularz koszyka przerobiony na `fetch` | Metoda oddaje starą wartość (P-02) |
| Około 900 twierdzeń dokumentacji | 63 rozbieżności: 15 opisanych przy problemach, 48 w załączniku |
| Poprawka z P-02 i P-03 na kopii | Niedziałające usuwanie wykryte na wolnej stronie; koszyk po 7 s przechodzi; 12 z 12 testów na sprawnej aplikacji |
| Poprawka z P-09 na kopii | Hasło tylko w trace; 727 testów frameworka zielonych |

### Czego nie sprawdzono

- **Linux, kontener, Firefox, WebKit.** Dostępny był tylko Windows z Chromium i Chrome.
- **Tryb z oknem.** Komputer był używany, więc okna i podpowiedzi przeglądarki pozostają
  nieocenione.
- **Prawdziwe SSO i CI na prawdziwym serwerze.** Kolejność kroków w przykładzie CI prześledziłem,
  komendy uruchomiłem lokalnie.
- **Aplikacja oparta na JavaScripcie (SPA)**, poza jednym formularzem przerobionym na `fetch`.
- **Czasy** mierzono na laptopie o zmiennym obciążeniu, więc liczą się proporcje, a nie sekundy.

## Załącznik: pozostałe rozbieżności w dokumentacji (P-48)

Każdą znalazł agent, porównując tekst z działającym kodem. Numery linii dotyczą commita
`cf7a47b`.

### README i przewodnik

| Miejsce | Co jest napisane | Jak jest naprawdę |
|---|---|---|
| README 169, 1624 | Duża liczba odfiltrowanych testów na v1 to testy v2 | Z 762 odfiltrowanych 728 to testy frameworka, 34 to v2 |
| README 267–316 | Diagram zależności między pakietami | Brakuje `config → core.types`, `infrastructure → core.types` i `workflows → config, core, test_data` |
| README 325 | Przykład metody `add_to_cart` | Metoda nazywa się `click_add_to_cart` |
| README 331–334 | `BasePage` to okna, karty i nawigacja | Ma też metody pobierania plików |
| README 413–418 | Każdy limit czasu musi być większy od zera | `nan` przechodzi |
| README 650–659 | Pusta zmienna `FW_*`: dwa przypadki | Jest trzeci: pusta liczba lub wybór z listy kończy się błędem |
| README 1045 | Log obejmuje każdą akcję | Tylko wybrane metody |
| README 1047, 1134 | Pole wrażliwe jest zamaskowane niezależnie od sposobu zapisu | `select_option` i `press` pokazują wartość; `.env.example` opisuje to poprawnie |
| README 1619 | Szukaj tekstu `UsageError: --env=` | Konsola wypisuje `ERROR: --env=` |
| `config/settings.py` 227 | `page_load_timeout` obejmuje czekanie na gotowość strony | Obejmuje je limit asercji; README ma rację |
| `shopmock-testy-przewodnik.md` 45 | Polecenie wypisuje hasło | Wypisuje tylko, czy jest ustawione |

### CONTRIBUTING

| Miejsce | Co jest napisane | Jak jest naprawdę |
|---|---|---|
| 199–202 | Kotwicą gotowości jest „prawie zawsze” `_title` | W 13 z 25 stron |
| 238, 1749 | Allure „może źle podstawić” `{env.user_email}` | Zawsze `AttributeError`, zanim metoda ruszy |
| 296–299 | Strona istniejąca tylko w v2 powinna być nadpisaniem | Wszystkie 8 takich stron leży wprost w `pages/` |
| 444–449 | Ostrzeżenie po dodaniu trzeciej wersji mówi, żeby dodać gałąź | Każe poprawić wartość |
| 578–580 | Zmiana w navbarze zawsze wymaga zmiany w wersji v2 | Tylko dla 7 getterów panelu admina, reszta się dziedziczy |
| 721–725 | Wzajemny import stron kategorii zatrzyma zbieranie testów | Test pada dopiero w trakcie |
| 767–769 | 85 adnotacji nawigatorów | 40 wskazuje inną stronę, 45 własną |
| 907–973, 1064 | Szablon testu v2 używa `env` | Wszystkie istniejące testy v2 używają `v2_env` |
| 994–996 | „CI uruchamia testy…” | Repozytorium nie ma konfiguracji CI |
| 1045–1050 | Powtórka nie nadpisuje dowodów | Trace i wideo nadpisuje (P-27) |
| 1155–1162 | `login_as_admin` bez hasła pada na limicie czasu | Zwraca stronę panelu, a test pada później |
| 1236–1242 | Nieudane `wait_for` zapisuje `WARNING` | Zapisuje `DEBUG` |
| 1243–1246 | Log odczytów jest wyłączony przy xdist | Tylko domyślnie; `FW_LOG_LOCATES=true` go włącza |
| 1287–1290 | W płaskim układzie każdy plik ma znacznik czasu | Trace, wideo i zrzuty go nie mają |
| 1403–1405 | 8 stron ma `data-testid`, bo ma go już v1 | Tych stron nie ma w v1, a v1 nie używa `data-testid` |
| 1408–1410 | `get_by_test_id` wymaga konfiguracji | `data-testid` jest domyślny |
| 1475–1477 | `75" TV` psuje selektor | Psuje go tylko apostrof |
| 1529–1542 | Podane polecenia sprawdzają warstwy | Nie widzą przypisań i `cart.page.locator(...)`; strażnik je widzi |
| 1698–1699 | Hook zgłasza te same błędy co skrypt przed commitem | Tylko część (P-31) |
| 1880–1898 | Do testów frameworka wystarczy jedna strona | Potrzebny jest też jeden test e2e i jedna metoda `get_*` |

### Rejestr decyzji

| Miejsce | Co jest napisane | Jak jest naprawdę |
|---|---|---|
| Decyzja 9, linia 1102 | v1: „34 passed, 34 deselected” | Wybranych jest 35; zwykłe `pytest` odfiltrowuje 762 |
| Decyzja 15 | Flagi wyłączają także „Zapisać hasło?” | Dla zwykłego profilu Chromium nie ma takiej flagi |
| Decyzja 17, linia 1657 | `FW_ALLURE_RESULTS_DIR` ustawia katalog wyników | W przebiegu pytest nic nie zmienia |
| Decyzja 28, linia 2407 | Log zapisuje pierwszą linię błędu asercji | Dla pól wrażliwych treść jest pomijana |
| Decyzja 28, linia 2422 | Limit asercji pilnuje test | Test sprawdza tylko wartość ustawienia |
| Decyzja 29, linia 2438 | Lista logowanych odczytów | Brakuje `all_inner_texts` i `all_text_contents` |
| Decyzja 33, linia 2800 | Odfiltrowania i izolacji `FW_*` pilnują testy | Odfiltrowania nie; izolacji tylko wtedy, gdy w powłoce jest zmienna `FW_*` |
| Decyzja 35, linia 3016 | Kontroli startowej przy `-n` pilnują testy | Sprawdzają tylko funkcję pomocniczą |
| Decyzja 37, linia 3186 | Strażnik wykryje, że trace przestał startować | Sprawdza tylko istnienie metody |
| Decyzja 40, linia 3339 | Test pilnuje przywracania klas Playwrighta | Nie sprawdza, czy fixture jest podłączona |
| Decyzje 3, 9, 11, 12, 16, 20, 22 | „Pinned by” | Zmiana wielu z tych zachowań nie psuje żadnego testu frameworka |

### Pozostałe pliki

| Miejsce | Co jest napisane | Jak jest naprawdę |
|---|---|---|
| `.cursor/README.md` 45, reguła 05 | Hook sprawdza to samo co strażnik warstw | Nie sprawdza reguły importów |
| `.cursor/README.md` 48, reguła 05 | Hook zgłasza wywołanie nieistniejącej metody | Tylko w `tests/e2e` |
| `.cursor/README.md` 49, reguła 05 | Hook zgłasza `Locator` w sygnaturze publicznej | Pomija argumenty podawane tylko po nazwie |
| `.cursor/README.md` 51 | Hook zgłasza import nieistniejącego modułu | Tylko w postaci `from X import` |
| `mock_app/README.md` 58 | Lista zmian robionych przez skrypty smoke | Pominięto zmianę nazwiska Johna |
| `test_data/users.py` 8 | Przykład z `CUSTOMER_FULL_NAME` | Taka nazwa nie istnieje |
