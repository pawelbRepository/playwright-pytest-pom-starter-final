# Ponowny przegląd frameworka testowego, 2026-12-26

- **Oceniany stan:** gałąź `poprawki-po-przegladzie`, czyli commit `cf7a47b` i niezatwierdzone
  poprawki. **Zakres:** całość, według `framework_review_prompt.md`.
- **Wykonawca:** Claude Code (model AI) i cztery agenty. Jeden zrobił pełny przegląd, trzy badały
  głębiej po kilka aspektów. Nie dostały pierwszego raportu ani listy poprawek.
- **„Ja”** oznacza sesję główną. To ona wprowadziła poprawki, więc punktem wyjścia są oceny
  agentów, a nie moje.
- **Pierwszy raport:** `framework_review_2026-12-26.md`.

## 1. Werdykt

**Tak, na tym frameworku można budować.** Pierwszy przegląd odpowiadał „można, ale nie ufaj
ślepo zielonemu wynikowi”. Zielony wynik znaczy teraz znacznie więcej: wprowadziłem do sklepu
31 błędów, po jednym naraz, i testy wykryły wszystkie. Są wśród nich wszystkie, które pierwszy
raport opisał jako krytyczne i wysokie luki w testach.

**Najmocniejsze.** Wyniki są powtarzalne: pełne zestawy obu wersji są zielone bez ani jednej
powtórki, na świeżej i używanej bazie, także w odwrotnej kolejności. Świeża instalacja i rozdział
o adopcji wykonane dosłownie kończą się na zielono, a błędna konfiguracja od razu zatrzymuje
przebieg.

**Najsłabsze.** Zostały luki w pokryciu (rozdział 3, P-18), na przykład filtr statusów zamówień
i walidacja danych karty. `tests/conftest.py` nadal łączy wiele ról w jednym pliku. Hasło zostaje
w `trace.zip`, bo Playwright nie umie go tam ukryć.

**Od czego zacząć:**

1. Zatwierdzić zmiany i raz uruchomić przykład CI z README na prawdziwym serwerze, na Linuksie.
   Tego nie dało się sprawdzić na tym komputerze.
2. Dopisać brakujące testy z P-18, zaczynając od widoków administratora i walidacji zakupu.
3. Przed użyciem z aplikacją rysowaną skryptem (SPA) poprawić natychmiastowe odczyty (N-01).

| | Pierwszy przegląd | Teraz |
|---|:---:|:---:|
| **Ogólna (średnia ważona)** | **5,7** | **7,7** |
| A. Czy wynikom można wierzyć? | 5,3 | 7,5 |
| B. Czy da się na tym budować? | 5,8 | 8,2 |
| C. Czy da się z tym pracować na co dzień? | 6,4 | 7,4 |

### Skąd się wzięły te oceny

1. Naprawiłem zasadne problemy z pierwszego raportu (załącznik A).
2. Agenty oceniły ten stan. Pełny przegląd dał **7,4**, trzy tematyczne razem **7,2**. Zgłosiły
   siedem poważnych problemów, częściowo tych samych.
3. Poważne i tanie w naprawie usunąłem i powtórzyłem próby, które je wykazały (załącznik B).
4. Te ostatnie poprawki sprawdziły dwa kolejne agenty. Zgłosiły 25 usterek, głównie drobnych.
   Prawie wszystkie naprawiłem, dwie opisałem.

Ocena końcowa jest wyższa od niższej z ocen agentów tylko tam, gdzie zniknął problem, który ją
ograniczał, albo gdzie głębsza próba go nie potwierdziła. Po punkcie 3 nikt niezależny nie
wystawiał już ocen, więc „Teraz” to moje wyliczenie.

## 2. Tabela ocen

Skala: **9–10** próbowano złamać i się nie udało, **7–8** można na tym polegać, **5–6** działa,
ale zawiedzie w realnej sytuacji, **3–4** trzeba przerobić przed użyciem, **1–2** szkodzi.
„Agenty” to ocena z pełnego przeglądu i z tematycznego, sprzed ostatnich poprawek. „Pewność”
mówi, jak głęboko zbadano aspekt.

| # | Aspekt | Waga | Przed | Agenty | Teraz | Pewność | Na czym opieram ocenę | Co dzieli od oceny wyżej |
|---|---|:---:|:---:|:---:|:---:|:---:|---|---|
| 1 | Wiarygodność przebiegu | ×2 | 5 | 8 / 7 | **8** | wysoka | Kody wyjścia w kilkunastu sytuacjach; pełne zestawy bez powtórek | P-04, N-02 |
| 2 | Testy e2e: asercje, pokrycie, czytelność | ×2 | 4 | 6 / 6 | **7** | wysoka | 31 z 31 moich zepsuć wykrytych; 17 z nich to luki wskazane przez agenty | P-18 |
| 3 | Izolacja i dane testowe | ×2 | 7 | 8 / 8 | **8** | wysoka | Kolejność losowa, odwrotna i równoległa, używana baza; awarie wymuszone w środku testu | N-03, N-07 |
| 4 | Synchronizacja i stabilność | ×2 | 5 | 7 / 7 | **7** | wysoka | Odpowiedzi po 6–7 s i strona wysyłana w częściach: zielone | N-01 |
| 5 | Architektura i warstwy | ×1 | 8 | 8 / 8 | **8** | wysoka | Rzeczywisty graf importów bez cykli; pomyłki w wersjach wykrywane | Trzecia wersja aplikacji wymaga pracy ręcznej (opisane) |
| 6 | Page objecty, komponenty, lokatory | ×1 | 6 | 8 / 9 | **9** | wysoka | Trafienia lokatorów policzone na prawie wszystkich ekranach; SKU ze znakami specjalnymi | Drobiazgi |
| 7 | Strażnicy i testy frameworka | ×1 | 5 | 7 / 8 | **8** | wysoka | 24 z 24 odłączonych mechanizmów wykryte; typowy zły kod zatrzymany | P-30, P-11 |
| 8 | Adopcja, CI i przenośność | ×2 | 5 | 8 / 8 | **8** | średnia | Instalacja od zera i adopcja wykonane dosłownie: zielone | Linux, kontener i inne przeglądarki niezbadane |
| 9 | Konfiguracja i uruchamianie | ×1 | 7 | 9 / 6 | **8** | wysoka | 28 wariantów konfiguracji; zapisana sesja, profil i certyfikat klienta na żywo | P-44, N-06 |
| 10 | Diagnostyka awarii | ×1 | 7 | 8 / 8 | **8** | wysoka | Osiem rodzajów awarii wyjaśnionych z samych plików | N-04 |
| 11 | Dane wrażliwe | ×1 | 5 | 6 / 5 | **7** | wysoka | Własne hasło i ciasteczko wyszukane we wszystkich plikach: zostają tylko w trace | Ograniczenie P-10; dane osobowe na zrzutach |
| 12 | Dokumentacja | ×1 | 7 | 8 / 7 | **8** | średnia | Przepisy wykonane dosłownie działają; 282 linki bez błędu | Objętość |
| 13 | Prostota i koszt utrzymania | ×1 | 6 | 6 / 6 | **6** | średnia | Zliczenia kodu, komentarzy i użyć | P-39 |

## 3. Problemy, które zostały

- **Ważność.** Wysoki: fałszywy wynik lub wyciek w rzadszej, ale realnej sytuacji. Średni:
  wprowadza w błąd lub kosztuje czas. Niski: bez wpływu na wynik. Krytycznych i wysokich nie ma.
- **Nakład.** S: do godziny. M: do dnia. L: więcej.
- **ID.** `P-` pochodzi z pierwszego raportu, `N-` jest nowe.

| ID | Ważność | Aspekt | Miejsce | Skutek | Skąd wiadomo | Nakład |
|---|---|:---:|---|---|---|:---:|
| P-18 | średni | 2 | `tests/e2e/` | Luki w pokryciu: lista niżej | uruchomione | M |
| N-01 | średni | 4 | `has_*`, `is_empty`, `clear_all_items` w `pages/` | Gdy skrypt dorysowuje listę lub komunikat, testy są czerwone przy sprawnej funkcji, a sprzątanie jest pomijane | uruchomione | M |
| P-04 | średni | 1 | `pytest.ini` | Zawieszona strona blokuje przebieg lokalny; limit jest tylko w przykładzie CI | uruchomione | S |
| N-02 | średni | 1 | `tests/test_marker_taxonomy.py` | `skip` bez powodu i `flaky(reruns=9)` nie budzą alarmu | uruchomione | S |
| N-03 | średni | 3 | `tests/conftest.py`, heurystyka nazw | Test, który zmienia wspólne dane, a nie ma tego w nazwie, trafi do fazy równoległej | uruchomione | M |
| N-04 | średni | 10 | `tests/conftest.py`, hook raportujący | Po awarii samego sprzątania nie ma zrzutu ani trace’a, jest tylko log | uruchomione | M |
| P-30 | średni | 7 | `tests/test_*.py` | Strażnicy nie widzą rzadszych zapisów: `p = page`, `raise AssertionError` w stronie, asercje tylko wewnątrz `if` | uruchomione | M |
| P-39 | średni | 13 | `tests/conftest.py`, dokumentacja | Duży koszt zmiany: 2822 linie, kilkanaście mechanizmów, ponad 60 tys. słów opisu | policzone | L |
| P-11 | niski | 7 | `tests/unit/` | Bez testu zostały mniej ważne podłączenia, m.in. `--output`, `FW_BROWSER` i ustawienia Firefoksa | uruchomione | M |
| P-44 | niski | 9 | `config/` | Zły `APP_VERSION` lub kanał przeglądarki: czytelny błąd, ale w każdym teście | uruchomione | S |
| N-06 | niski | 9 | `config/settings.py` | `FW_ALLURE_RESULTS_DIR` i `FW_APP_VERSION` w testach nic nie robią; README o tym mówi | uruchomione | S |
| N-07 | niski | 3 | `test_account.py`, `test_v2_reviews.py` | Po przebiegu ubitym w trakcie testu blokady Jane zostaje zablokowana; komunikat to mówi | uruchomione | S |
| P-41 | niski | 13 | `core/base_page.py`, `pages/` | Kilkanaście metod bez użycia | policzone | S |
| N-08 | niski | 7 | `tests/test_marker_taxonomy.py` | Fałszywy alarm przy `from pytest import mark` | uruchomione | S |

**P-18, czego testy nie sprawdzają:** cena na karcie katalogu, suma na kroku podsumowania
i w widokach administratora, filtr statusów zamówień, produkt ukryty przez administratora, granica
filtra ceny, sortowanie rosnące, szukanie po SKU, walidacja danych karty, metoda dostawy na
zamówieniu, znacznik koszyka. Agenty zepsuły każdą z tych rzeczy, a testy pozostały zielone.
*Poprawka:* dopisywać po jednym teście, zaczynając od widoków administratora i walidacji karty.

**N-01, odczyty bez czekania.** `has_product()`, `has_any()` i podobne czytają stan natychmiast.
W ShopMock to działa, bo serwer wysyła gotową stronę. Gdy agent dorysowywał tabele skryptem po
1,2 s, 4 z 5 testów były czerwone, a produkt testowy został w bazie. *Poprawka:* przed odczytem
poczekać na wiersz albo na komunikat o pustej liście, tak jak robią to czytniki list.

**P-04, limit czasu testu.** pytest 9 ma go w sobie: `faulthandler_timeout`
i `faulthandler_exit_on_timeout`. Sprawdziłem na zapętlonej stronie: z `-n` pada tylko zawieszony
test, bez `-n` kończy się cały przebieg. Domyślnie go nie włączyłem, bo lokalnie przerywałby
debugowanie. *Poprawka:* gdy to nie przeszkadza, dopisać obie opcje do `pytest.ini`.

**N-04, awaria sprzątania.** Hook dostaje ją, gdy strona jest już zamknięta, a wtyczka zostawia
trace tylko po awarii samego testu. *Poprawka:* wspólna fixture do sprzątania, która przy błędzie
robi zrzut przed zamknięciem strony.

**Poza oceną: usterki samej aplikacji.** Nadal są dwie, których nie wymienia
`mock_app/README.md`. Usunięcie produktu leżącego w koszyku daje klientowi błąd 500, a `?next=`
przy logowaniu prowadzi pod dowolny obcy adres.

## 4. Kwestionowane decyzje i ograniczenia

- **P-10, hasło w `trace.zip`.** Playwright nie ma opcji maskowania. README i decyzja 22 mówią
  teraz wprost, żeby używać kont testowych i nie publikować katalogu `playwright/`, a przykład CI
  wysyła tylko `allure/`. To się broni, dopóki zespół tego przestrzega. Mniejsze ryzyko daje
  zapisana sesja: hasło nie jest wtedy w ogóle wpisywane.
- **Powtórka nieudanego testu (decyzja 16).** Test, który przeszedł dopiero za drugim razem, daje
  kod 0. Uzasadnienie zakłada, że ktoś czyta listę `RERUN`. W przebiegu bez `-n` można włączyć
  `--fail-on-flaky`, wtedy powtórka kończy go kodem 7. Z `-n` ta opcja nic nie robi, bo wtyczka
  liczy powtórki w procesach roboczych (jedno i drugie sprawdzone).
- **N-03, rozpoznawanie zmian danych po nazwie testu (decyzja 13).** Rejestr nazywa to siatką
  bezpieczeństwa. Zwykła nazwa bez czasownika ją omija.
- **P-39, historia zmian w komentarzach i rejestrze.** Opis reguły i jej powodu się broni.
  Opis poprzednich wersji powtarza to, co przechowuje git.

## 5. Co działa dobrze

- **Uprawnienia.** Każde usunięcie kontroli właściciela lub roli zostało wykryte, przez dwa
  agenty niezależnie. Testy odmowy nie psują danych, gdy blokada zawiedzie.
- **`BasePage._click_and_load`.** Odpowiedzi po 6–7 s i strona wysyłana w częściach nie zepsuły
  żadnego testu. Usuwanie, które nic nie usuwa, jest wykrywane także na wolnej stronie.
- **Izolacja.** Losowa i odwrotna kolejność, używana baza i cztery procesy naraz: zielone bez
  powtórek.
- **Głośne błędy.** Brak hasła, zła nazwa środowiska, wyłączony sklep, literówka w `FW_*`
  i w `environments.json` kończą się jednym komunikatem i kodem 4, także z `-n`.
- **Nieudane logowanie.** Komunikat podaje konto, adres i tekst ze strony.
- **Adopcja.** Dwa agenty przeszły rozdział 11 na własnych małych aplikacjach: 788 i 782 zielone
  testy frameworka, bez czerwonych.
- **Strażnicy.** Mają testy własnych detektorów i sprawdzają, czy w ogóle coś skanują. Złapali
  też mój własny skrót przy tych poprawkach.

## 6. Plan działania

| Kolejność | Co | ID | Nakład | Próba, która potwierdzi efekt |
|---|---|---|:---:|---|
| Najpierw | Zatwierdzić zmiany; uruchomić przykład CI na Linuksie | — | S | Zielony przebieg na czystej maszynie |
| Najpierw | Brakujące testy: widoki administratora, walidacja karty, cena na karcie katalogu | P-18 | M | Te same zepsucia dają czerwony wynik |
| Potem | Zakaz `skip` bez powodu i własnych powtórek | N-02 | S | Trzy próbne testy odrzucone |
| Potem | Zrzut po awarii sprzątania | N-04 | M | Celowo zepsuty finalizer zostawia zrzut |
| Przed SPA | Odczyty, które czekają na jedną z dwóch gałęzi widoku | N-01 | M | Tabela dorysowana po 1,2 s: testy zielone |
| Kiedyś | Podział `conftest.py` na wtyczki; testy podłączenia już go chronią | P-39 | L | 24 odłączenia nadal wykrywane, przebieg z `-n` |
| Można zostawić | Pozostałe niskie | — | S każde | — |

## 7. Próby i zakres

### Uruchomione zestawy, stan końcowy

| Zestaw | Baza | Wynik |
|---|---|---|
| `-m framework`, `-n 3` | — | 841 zielonych, 7 pominiętych |
| e2e v1, dwie fazy według dokumentacji | świeża | 11 + 29, bez powtórek |
| e2e v1, odwrotna kolejność, `--reruns=0` | używana | 40 z 40 |
| e2e v2, dwie fazy według dokumentacji | świeża | 31 + 45, bez powtórek |
| e2e v2, odwrotna kolejność, `--reruns=0` | używana | 76 z 76 |

Sześć z siedmiu pominięć zdarza się tylko z `-n`, siódme dotyczy systemów POSIX.

Na stanie sprzed ostatnich poprawek:

| Zestaw | Wynik |
|---|---|
| Świeża instalacja (pytest 9.2.0, Playwright 1.62.0, xdist 3.9.0) | 819 testów frameworka, 39 v1 i 74 v2, bez powtórek |
| v2 `smoke` z zapisaną sesją i osobno z profilem przeglądarki | 21 i 21 zielonych |
| v2 bez `destructive`, z zapisaną sesją i `-n 2` | 44 zielone |
| v2, losowa kolejność, faza druga z `-n 4` | 30 + 44 zielone |

### Zepsucia aplikacji

Serie częściowo się pokrywają. „Podejrzane miejsca” dobierano celowo tam, gdzie spodziewano się
luki.

| Kto | Co zepsuto | Wykryto |
|---|---|:---:|
| Ja, po pierwszej turze poprawek | 14 błędów: uprawnienia, cudze dane, sumy, treść zamówienia, usuwanie, sortowanie | 14 z 14 |
| Agent, pełny przegląd | 37 błędów, także w podejrzanych miejscach | 17 z 37 |
| Agent, aspekty 1–4 | Błędy, które testy powinny wykryć, v2 i v1 | 26 z 28 |
| Agent, aspekty 1–4 | Podejrzane miejsca, v2 i v1; 26 potwierdzonych osobną sondą | 0 z 38 |
| Ja, po ostatnich poprawkach | 17 błędów wybranych z niewykrytych przez agenty | 17 z 17 |

### Naruszenia reguł i odłączone mechanizmy

| Kto | Próba | Wykryto |
|---|---|:---:|
| Agent, pełny przegląd | 39 naruszeń, także w rzadkich zapisach, przed ostatnimi poprawkami | 12 z 39 |
| Agent, aspekty 5–8 | 38 mechanizmów odłączanych pojedynczo, przed ostatnimi poprawkami | 22 z 38 |
| Ja, stan końcowy | 24 mechanizmy `conftest.py` odłączane pojedynczo | 24 z 24 |

### Pozostałe próby

| Próba | Wynik |
|---|---|
| Własne hasło: nieudane wpisanie i nieudany `expect`, trzy ustawienia maskowania | Tylko w `trace.zip` |
| Ciasteczko sesji i token: martwy port, przekroczony czas, błąd 404 | W treści błędu `****` |
| Zapętlona strona z limitem czasu testu | Koniec po limicie; z `-n` drugi test przeszedł |
| Błąd 500 po kliknięciu, w przeglądarce | Dwa testy, 7 s, komunikat z adresem i kodem |
| Awaria testu na innej stronie, a potem sprzątanie | Produkt, kategoria, nazwisko Johna i blokada Jane przywrócone |
| `check_session.py` ze złym plikiem sesji, kanałem i pustym profilem | Kod 4 i przyczyna |
| Certyfikat klienta z lokalnym serwerem mTLS | Przeglądarka wchodzi, sonda zwraca `SIGNED IN` |
| Przykład CI, komendy wykonane na Windows | Wszystkie przeszły; sam workflow nie był uruchomiony |

### Czego nie sprawdzono

- **Linux, kontener, Firefox, WebKit.** Dostępny był tylko Windows z Chromium.
- **Tryb z oknem i prawdziwy Chrome.** Wszystkie przebiegi szły bez okna.
- **Prawdziwe SSO i CI na prawdziwym serwerze.**
- **Nowsze wersje Playwrighta.** Framework trzyma się 1.62; README mówi, jak podnieść wersję.
- **Czasy.** Komputer dzieliło do czterech agentów, więc nie nadają się do oceny szybkości.

## Załącznik A: co stało się z problemami z pierwszego raportu

| ID | Ważność | Co było | Co zrobiono |
|---|---|---|---|
| P-01 | krytyczny | Trzy testy zielone mimo zepsutej funkcji | **Naprawione.** Nowe konto widzi pustą historię, sortowanie sprawdza dwie pozycje, lista życzeń jest sprawdzana drugim klientem (`SM-TC-010`) |
| P-02 | wysoki | Odczyt strony, która jeszcze się rysuje | **Naprawione.** `BasePage._click_and_load` czeka na cały dokument; używa go 64 kliknięcia, a strażnik pilnuje reszty |
| P-03 | wysoki | 5 s zamiast 30 s na stronę po kliknięciu | **Naprawione** tą samą metodą |
| P-04 | wysoki | Zawieszona strona blokuje przebieg | **Częściowo.** Hook po awarii już się nie blokuje. Limit czasu testu, wbudowany w pytest 9, jest w przykładzie CI, a lokalnie wyłączony |
| P-05 | wysoki | Celowy defekt zasłania sumę zamówienia | **Naprawione.** Demo jest w osobnym pliku, który nie wchodzi do zwykłych przebiegów |
| P-06 | wysoki | Brak hasła admina daje kod 0 | **Naprawione.** Kod 4; świadomy przebieg bez admina to `-m "not admin"` |
| P-07 | wysoki | Uprawnienia bez testów | **Naprawione.** Wszystkie trasy admina, cudzy koszyk i cudze potwierdzenie |
| P-08 | wysoki | Treść zamówienia bez testów | **Naprawione.** Zakup dwóch produktów, porównanie pozycji, adresu i sumy |
| P-09 | wysoki | Hasło w konsoli, logu i raportach | **Naprawione**, także przy `FW_LOG_ACTIONS=false` i w treści nieudanego `expect` |
| P-10 | wysoki | Hasło w `trace.zip` | **Tylko opisane** w README i rejestrze; Playwright nie umie go ukryć |
| P-11 | wysoki | Odłączonych mechanizmów nikt nie zauważa | **Naprawione** dla 24 mechanizmów `conftest.py` |
| P-12 | wysoki | Strażnicy przepuszczają typowe błędy | **Naprawione** dla `page.click("#x")`, `time.sleep`, `assert True`, `count() >= 0`, połkniętych asercji, prywatnych lokatorów i testów samej obecności |
| P-13 | wysoki | Świeża instalacja jest czerwona | **Naprawione.** Playwright i jego wtyczka trzymane przy sprawdzonej wersji |
| P-14 | wysoki | `$1,234.50` czytane jako `234.50` | **Naprawione.** Nieznany zapis to `ValueError`, minus jest zachowany |
| P-15 | średni | Adopcja kończy się czerwonymi testami | **Naprawione** |
| P-16 | średni | Przykład CI nie rusza | **Naprawione** w README. Aktywnego pliku CI nie dodałem |
| P-17 | średni | Powtórka ukrywa błąd na świeżej bazie | **Naprawione**; przebieg wypisuje też testy, które potrzebowały powtórki |
| P-18 | średni | Pozostałe luki w pokryciu | **Częściowo:** zużyty kupon i SAVE20, różne hasła, darmowy odbiór, dwukrotne dodanie produktu, reguły statusów, pełne porównanie recenzji i CSV. Reszta w rozdziale 3 |
| P-19 | średni | Sprzątanie nic nie robi po awarii | **Naprawione**, także przywracanie nazwiska Johna i odblokowanie Jane |
| P-20 | średni | Listy admina zwalniają z każdym przebiegiem | **Naprawione** |
| P-21 | średni | Ostrzeżenie nie zna nazw | **Częściowo:** sześć nowych czasowników |
| P-22 | średni | Dwa testy nie czekają na stronę | **Naprawione** |
| P-23 | średni | Zablokowana akcja wraca jak udana | **Naprawione** razem z P-02 |
| P-24 | średni | Dwie metody nie działają zgodnie z opisem | **Naprawione** |
| P-25 | średni | Test nie widzi, że zniknęło pytanie | **Naprawione** |
| P-26 | średni | Nieudane logowanie bez śladów | **Naprawione** |
| P-27 | średni | Powtórka kasuje trace pierwszej próby | **Naprawione**; płaski układ raportów opisany |
| P-28 | średni | Mylące komunikaty | **Częściowo:** odrzucony formularz i błąd 500 po kliknięciu mają teraz przyczynę w komunikacie |
| P-29 | średni | Zapomniany `@version_page`, literówka w nadpisaniu | **Naprawione** |
| P-30 | średni | Testy spoza `tests/e2e` omijają reguły | **Naprawione** w tej części; rzadsze zapisy zostały (rozdział 3) |
| P-31 | średni | Hook edycji bez testów | **Naprawione**; skrypt przed commitem bez zmian |
| P-32 | średni | Kontrola startowa odrzuca działające aplikacje | **Naprawione** |
| P-33 | średni | Opcje ignorowane po cichu | `--output` **naprawione**; `--device` i kilka `--browser` opisane |
| P-34 | średni | Gotowa sesja a logowanie klienta | **Naprawione** w drugiej turze: sesja tego klienta jest używana, cudza odkładana |
| P-35 | średni | Dane osobowe w logu mimo maskowania | **Naprawione** w logu; zrzuty i źródło strony opisane w README |
| P-36 | średni | Nieprawdziwe twierdzenia | **Naprawione** |
| P-37 | średni | Sprzeczne zalecenia | **Naprawione** |
| P-38 | średni | Wideo każdego testu | **Naprawione:** domyślnie wyłączone |
| P-39 | średni | Wielki `conftest.py` | Pominięte: duża zmiana bez zmiany działania |
| P-40–P-44, P-46–P-48 | niski | Drobiazgi | Zrobione tylko te na kilka linii: testy kwot, `Secret` z wyrównaniem, `.gitignore`, `press_sequentially` w logu, SKU ze spacją, zatrzymywanie sklepu na Windows, większość rozbieżności w dokumentacji |
| P-45 | niski | `nan`, milisekundy, `.env` z BOM | **Naprawione** |

## Załącznik B: co znalazł ponowny przegląd

### Poważne, wszystkie naprawione

| Co znaleziono | Co zrobiono | Próba po naprawie |
|---|---|---|
| Test płatności nie widzi pełnego numeru karty na potwierdzeniu | Karta z różnymi czwórkami cyfr, porównanie całego tekstu | Dwa błędy, oba wykryte |
| Testy edycji, usuwania z koszyka, recenzji i eksportu CSV sprawdzają tylko część skutku | Asercje na tym, co miało się nie zmienić, i na zapisanej treści | Siedem błędów, wszystkie wykryte |
| Pulpit, lista zamówień i statusy: zielone przy zepsutych danych | Licznik porównany z listą; niedozwolona zmiana statusu wysłana do serwera | Trzy błędy, wszystkie wykryte |
| Brak testów reguł pieniędzy i rejestracji | Kupon po zamówieniu, dwukrotne dodanie produktu, darmowy odbiór, różne hasła, ponowne logowanie | Pięć błędów, wszystkie wykryte |
| Hasło w treści nieudanego `expect` | Zamiana na `****` | Zero trafień poza trace |
| Ciasteczko sesji w treści nieudanego żądania | Ukryte nagłówki `cookie`, `set-cookie` i `authorization` | Zero trafień |
| Zapisana sesja wywraca logowanie klienta | Sesja tego klienta jest używana, cudza odkładana | 21 z 21 zamiast 0 z 11 |

Ostatni punkt to P-34 z pierwszego raportu. Wycofałem go jako świadomą decyzję, a to był błąd:
przewodnik i README obiecywały, że taki przebieg działa.

### Średnie i niskie

**Naprawione:** błąd 500 po kliknięciu nazwany od razu · literówka w kluczu `environments.json`
zatrzymuje przebieg · kod wyjścia `check_session.py` przy awarii · prywatne lokatory w testach,
strona oddana bez czekania, asercje zawsze prawdziwe, testy samej obecności i sekundy zamiast
milisekund wykrywane przez strażników · testy podłączenia logu akcji, opcji przeglądarki, limitów
i bramek · SKU ze spacją · `xfail`, który zaczął przechodzić, psuje przebieg · druga faza CI rusza
mimo czerwonej pierwszej.

**Poprawione opisy:** znacznik `regression`, pierwsze logowanie z profilem, zakres
`FW_MASK_PERSONAL_DATA`, trzecia wersja aplikacji, `check_session.py` w rozdziale o adopcji, ile
trzeba przeczytać przed dopisaniem testu, `--fail-on-flaky`, znaki specjalne w `.env`, liczby bez
pokrycia.

**Zostawione:** wszystko, co jest w tabeli w rozdziale 3. `expect.soft` nie jest objęte ukrywaniem
haseł; rejestr o tym mówi, a repozytorium go nie używa.
