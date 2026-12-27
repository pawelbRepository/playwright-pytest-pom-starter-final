# Analiza bazy frameworka jako startera dla innych projektów, 2026-12-27

- **Co oceniam:** część wspólną, którą przejmie każdy nowy projekt (`core/`, `config/`, `infrastructure/`,
  `utils/`, `tests/conftest.py`, strażnicy i testy frameworka), oraz szablony: historyjki, przypadki
  testowe, reguły i skille dla agentów AI, przepisy na kod.
- **Czego nie oceniam:** testów sklepu ShopMock. Sklep jest tu tylko przykładem użycia.
- **Oceniany stan:** gałąź `poprawki-po-przegladzie`, czyli commit `cf7a47b` i niezatwierdzone poprawki. **W
  ramach tej analizy kod nie był zmieniany.**
- **Co było dalej:** poprawki i stan każdego problemu opisuje `framework_poprawki_bazy_2026-12-27.md`.
- **Wykonawca:** Claude Code (model AI) i 16 agentów. Osiem zbadało po jednym obszarze, osiem następnych
  próbowało obalić ich wnioski. „Ja” oznacza sesję główną, która powtórzyła najważniejsze próby i wystawiła
  oceny.

**Słowniczek**

- *Baza*: część wspólna. *Adopcja*: przeniesienie frameworka na inną aplikację.
- *SPA*: aplikacja, która rysuje ekran w przeglądarce i dociąga dane w tle (React, Angular, Vue).
- *Strażnik*: test, który pilnuje reguł kodu, np. „strony nie robią asercji”. *Strażnik przypadków* to
  `tests/test_test_case_corpus.py`, który sprawdza pliki w `test-cases/`.
- *Haki*: funkcje `pytest_*` w `conftest.py`. *Hook*: skrypt, który Cursor uruchamia po edycji pliku.
  *Skill*: instrukcja dla agenta AI do jednego zadania.
- *Kod 4*: kod wyjścia, którym framework oznacza źle uruchomiony przebieg. CI pokazuje go jako błąd.
- *§ z numerem* (np. §22): punkt w `INTENTIONAL_DECISIONS.shared.md`. *Rozdział 11*: zawsze rozdział 11 w
  `CONTRIBUTING.md`, czyli instrukcja adopcji. Pozostałe rozdziały to rozdziały tego dokumentu.

## 1. Najkrócej

**Ocena ogólna: 6,4 na 10. To dobra podstawa startera. Prosty projekt może ją wziąć już dziś, ale zanim
stanie się starterem dla wszystkich zespołów, trzeba naprawić sześć poważnych problemów.** Każda poprawka
kodu to od jednej do kilkunastu linii i każda została wypróbowana na kopii.

**Najmocniejsze.** Baza jest naprawdę oddzielona od sklepu. Cztery agenty niezależnie podłączyły do niej
inne aplikacje według instrukcji, a tam, gdzie policzono zmiany, w `core/`, `infrastructure/` i `utils/`
było ich zero. Dziennik, raporty i czytelne komunikaty o błędach działają w nowym projekcie od razu.

**Najsłabsze.** Sześć pułapek, które wychodzą dopiero w innym projekcie albo przy innym sposobie
uruchamiania:

| Nr | Co się stanie |
|---|---|
| P-01 | W aplikacji React hasło konta trafi do raportu Allure. |
| P-02 | Hasło trzeciej roli, dodanej według README, też tam trafi. |
| P-03 | Szablon strony da w SPA zielone testy, choć funkcja nie działa. |
| P-05 | Bez głównego hasła testy zostaną pominięte, a wynik może być zielony. |
| P-06 | Testy pójdą na inny adres niż podany w `--base-url`. |
| P-04 | Pod adresem ze ścieżką (`https://host/app`) stanie już pierwszy test. |

**Czy brać starter już dziś?**

| Następny projekt | Odpowiedź |
|---|---|
| Strony rysowane na serwerze, klient i admin z loginem e-mail, adres bez ścieżki | **Tak.** Usuń dwa pliki testów sklepu (P-29), a przy jednej wersji zostaw nazwy `V1` i `V2` (P-11). |
| Dowolna aplikacja pod adresem ze ścieżką | Po naprawie P-04 |
| SPA (React, Angular, Vue) | Po naprawie P-01 i P-03 |
| Trzy role lub więcej | Po naprawie P-02 |
| E2e razem z testami API albo osobny adres dla każdej gałęzi | Po naprawie P-05 i P-06 |
| Jedna lub dwie osoby i około 30 testów | Można, ale prostszy starter też wystarczy. Ta baza zwraca się przy SSO, kilku wersjach aplikacji lub większym zespole. |

**Co zrobić najpierw** (całość w rozdziale 8): ukryć hasła w raporcie, usunąć fałszywą zieleń, obsłużyć
adres ze ścieżką. Potem uzupełnić instrukcję adopcji: lista kontrolna, reguły dla agentów, historia gita.

**Szablony historyjek, testów i reguł** są w większości poprawne. Przed użyciem trzeba poprawić szablon
strony (P-03) i jedno zdanie w regule o hasłach (P-02). Nie są jeszcze optymalne dla innych projektów, bo
zasady ogólne są w nich wymieszane z faktami o sklepie (rozdział 5).

**Dlaczego niżej niż 7,7 z poprzedniego raportu?** Tamta ocena odpowiadała na pytanie, czy framework dobrze
testuje ShopMock. Ta odpowiada na pytanie, co się stanie, gdy przejmie go inny projekt. Kod się nie
pogorszył, zmieniła się miara.

## 2. Oceny

Skala: **9–10** próbowano złamać i się nie udało, **7–8** można na tym polegać, **5–6** działa, ale
zawiedzie w realnej sytuacji, **3–4** trzeba przerobić przed użyciem.

Problem wysoki ogranicza ocenę aspektu do 6, średni do 8. To górne granice: kilka problemów średnich naraz
obniża ocenę do 7, a do 6, gdy dotykają prawie każdego projektu. Problem liczy się w każdym aspekcie,
którego dotyczy. Aspekty 1–4 liczą się podwójnie, bo na nich stoi każdy nowy projekt. „Pewność” jest wysoka,
gdy ocena opiera się na próbach, a średnia, gdy częściowo na lekturze i szacunku.

| # | Aspekt | Waga | Ocena | Pewność | Co najbardziej obniża |
|:---:|---|:---:|:---:|:---:|---|
| 1 | Architektura i warstwy | ×2 | **7** | wysoka | P-11, P-12 |
| 2 | Oddzielenie od przykładu, adopcja, aktualizacje | ×2 | **7** | wysoka | P-14, P-15 |
| 3 | Narzędzia stron i synchronizacja | ×2 | **6** | wysoka | **P-03, P-04** |
| 4 | Integracja z pytest | ×2 | **6** | wysoka | **P-05, P-06** |
| 5 | Konfiguracja, środowiska, logowanie | ×1 | **6** | wysoka | **P-02**, P-12 |
| 6 | Diagnostyka awarii | ×1 | **7** | wysoka | P-09, P-10 |
| 7 | Dane wrażliwe | ×1 | **6** | wysoka | **P-01, P-02**, P-08 |
| 8 | Strażnicy i testy frameworka | ×1 | **7** | wysoka | P-19, P-20 |
| 9 | Szablony i materiały dla agentów | ×1 | **6** | wysoka | **P-03**, P-25 |
| 10 | Dokumentacja i próg wejścia | ×1 | **6** | wysoka | **P-02, P-03**, P-16 |
| 11 | Przenośność, wersje, CI | ×1 | **7** | średnia | P-23, P-24 |
| 12 | Prostota i koszt utrzymania | ×1 | **6** | średnia | P-17 |
| 13 | Kompletność jako starter | ×1 | **6** | wysoka | **P-02**, P-13 |
| | **Ogółem (średnia ważona)** | | **6,4** | | |

### Z czego wynika każda ocena

**1. Architektura i warstwy: 7**
- *Za:* podział warstw jest prawdziwy, a nie tylko narysowany (M-1). Własna strona bazowa, komponent,
  wariant dla innej marki i dodatkowe haki weszły bez zmian w bazie.
- *Przeciw:* wersje V1/V2 wpisane na stałe (P-11), dokładnie dwa konta (P-12), nikt nie pilnuje importów z
  bazy do stron (P-34).
- *Do 8:* usunąć te trzy ograniczenia.

**2. Oddzielenie od przykładu, adopcja i aktualizacje: 7**
- *Za:* instrukcja działa (M-2). Poza usuwanym przykładem zmieniło się 5 plików: 18 linii dodanych, 103
  usunięte. Przy zachowanej historii gita pliki bazy scalają się bez konfliktu (M-3).
- *Przeciw:* sposobu aktualizacji nikt nie opisał (P-14), reguły i dokumenty zostają o sklepie (P-15), dwa
  pliki testów potrafią zatrzymać cały zestaw (P-29).
- *Do 8:* uzupełnić rozdział 11 i §19.

**3. Narzędzia stron i synchronizacja: 6**
- *Za:* mechanizmy czekania są dobre. `_click_and_load` działa też tam, gdzie adres zmienia się bez
  przeładowania, a czytnik list z szablonu był poprawny w 32 z 32 prób.
- *Przeciw:* **dwa problemy wysokie**: szablon uczący złego sprawdzania (P-03) i adres ze ścieżką (P-04). Do
  tego za krótki limit na dane (P-18).
- *Do 8:* dwie pojedyncze linie i krótki rozdział o SPA.

**4. Integracja z pytest: 6**
- *Za:* bardzo odporna (M-7), a zły start kończy się czytelnie (M-6).
- *Przeciw:* **dwa problemy wysokie**, oba dają zielony wynik, który nie znaczy tego, co się wydaje:
  pominięte testy przy braku hasła (P-05) i testy na innym adresie niż podany (P-06). Do tego sama nazwa
  testu potrafi dać czerwony wynik (P-21).
- *Do 8:* kilka małych zmian w istniejących mechanizmach.

**5. Konfiguracja, środowiska i logowanie: 6**
- *Za:* nowe środowisko to jeden wpis w JSON, a nowe ustawienie to 6 linii w 2 plikach. Dla SSO są trzy
  drogi.
- *Przeciw:* **problem wysoki**: hasło trzeciej roli jawne w Allure (P-02). Dalej: tylko dwa konta (P-12),
  brak przepisu na sesję (P-13), gwiazdki zamiast hasła w formularzu API (P-07).
- *Do 7–8:* ochrona każdego pola `*_password`, poprawka formularza API i dwa przepisy.

**6. Diagnostyka awarii: 7**
- *Za:* z plików przebiegu razem z `trace.zip` da się wyjaśnić każdą z sześciu wywołanych awarii (M-5).
  Zrzut i kod strony powstają dla każdej otwartej karty i każdej próby.
- *Przeciw:* bez `trace.zip`, którego nie wolno publikować, nie wiadomo, które żądanie padło (P-09), a w
  dzienniku nie widać `expect(page)` (P-10).
- *Do 8:* te dwie poprawki.

**7. Dane wrażliwe: 6**
- *Za:* hasła klienta i admina wpisane w pole nie trafiają do dziennika, do raportu `pytest-html` ani do
  komunikatów błędów. Dwa ustawienia razem usuwają z plików tekstowych wszystkie wpisane wartości.
- *Przeciw:* **dwa problemy wysokie**: hasło w kodzie strony React dołączanym do Allure (P-01) i hasło
  trzeciej roli (P-02). Dalej: angielska lista ukrywanych pól (P-08) i dwie drogi, które omijają osłonę
  (P-30).
- *Do 8:* naprawić te cztery rzeczy.

**8. Strażnicy i testy frameworka: 7**
- *Za:* przeżywają usunięcie sklepu (M-8), a `conftest.py` jest dobrze pilnowany (M-9). Z 60 celowych
  uszkodzeń bazy wykryto 41.
- *Przeciw:* przechodzą typowe puste asercje (P-19) i testy, których nikt nie uruchamia (P-20). Narzędzia
  `BasePage` są słabo pilnowane (P-33).
- *Do 8:* te trzy uzupełnienia, razem kilkadziesiąt linii.

**9. Szablony i materiały dla agentów: 6**
- *Za:* przepisy działają po wklejeniu, ścieżki i nazwy w regułach są aktualne (M-11), a zasady
  projektowania przypadków są dobre.
- *Przeciw:* **problem wysoki** w najczęściej kopiowanym szablonie (P-03). Dalej: strażnik przypadków zna
  tylko sklep (P-25), hook zgłasza dobre metody (P-26), wszystko działa tylko w Cursorze (P-27).
- *Do 7–8:* pięć zmian wymienionych na końcu rozdziału 5.

**10. Dokumentacja i próg wejścia: 6**
- *Za:* README od razu kieruje nowy projekt do rozdziału 11, a ten uczciwie wymienia pułapki. Cztery agenty
  przeszły tę drogę do końca. Komunikaty błędów mówią, co poprawić.
- *Przeciw:* **dwa problemy wysokie mają źródło w przepisach**: dodanie roli w README (P-02) i szablon
  strony w `CONTRIBUTING.md` (P-03). Do tego za dużo tekstu na start i te same fakty w kilku miejscach
  (P-16).
- *Do 8:* poprawić oba przepisy i dodać listę kontrolną na początku rozdziału 11.

**11. Przenośność, wersje i CI: 7**
- *Za:* nowsze wersje narzędzi prawie bez zmian (M-4), trzy silniki przeglądarek (M-10).
- *Przeciw:* tryb telefonu (P-23), język i strefa zależne od maszyny (P-24). Linuksa i prawdziwego serwera
  CI nikt nie sprawdził.
- *Do 8:* te dwie poprawki i jeden przebieg w CI.

**12. Prostota i koszt utrzymania: 6**
- *Za:* mało martwego kodu, narzędzia analizy nie znalazły prawdziwego błędu, start testu nie jest
  wolniejszy (M-12).
- *Przeciw:* 2779 linii kodu, z czego 41% w jednym pliku (P-17). Komentarzy i opisów jest więcej niż kodu, a
  na każdą linię bazy przypadają prawie trzy linie testów.
- *Dlaczego 6:* nie 7, bo zmiana w środku wymaga dobrej znajomości pytest i Playwright, a tego nie naprawi
  jedna poprawka. Nie 5, bo zwykły użytkownik nie musi tam zaglądać.

**13. Kompletność jako starter: 6**
- *Za:* rdzeń jest: wersje, dziennik, raporty, ponowienia z dowodami, SSO, podział na testy równoległe,
  ochrona przed pustym przebiegiem.
- *Przeciw:* **problem wysoki** przy pierwszym typowym rozszerzeniu, czyli dodaniu roli (P-02). Prawie każdy
  projekt dopisze też sam logowanie raz na sesję i dane przez API (P-13). Nie ma listy zmian (P-14) ani
  pliku CI (P-46).
- *Do 7:* poprawka P-02 i przepisy na sesję, API i role. Nowych mechanizmów w bazie nie trzeba, każda z tych
  rzeczy mieści się w 25–30 liniach.

## 3. Mocne strony

Prawie każdy punkt opiera się na próbie. Gdzie sprawdzono tylko kod, jest to napisane. „Adopcje” to cztery
próby, w których agenty niezależnie od siebie usunęły sklep według rozdziału 11 i podłączyły własną małą
aplikację, w tym SPA. Piąty agent dopisał strony i test dla zmyślonej przychodni, korzystając tylko z reguł.

| # | Mocna strona | Na czym opieram |
|---|---|---|
| M-1 | **Baza prawie nie zna sklepu.** W `core/`, `infrastructure/` i `utils/` jedyny kod pochodzący ze sklepu to lista dwóch wersji w `core/types.py` (P-11). Reszta to wzmianki w komentarzach. | Zliczenie w kodzie i rzeczywisty graf importów. W adopcjach, w których to policzono, zmieniono w tych katalogach 0 linii. |
| M-2 | **Adopcja według instrukcji działa.** W trzech próbach pierwszy własny test był zielony od razu. | Cztery adopcje krok po kroku i próba z przychodnią. W największej (13 testów SPA) część testów padła, bo użyto szablonu z P-03. |
| M-3 | **Poprawki startera da się tanio pobierać**, jeśli projekt zachował historię gita. | Prawdziwa aktualizacja 121 plików: 0 konfliktów w plikach bazy, zostają proste konflikty na usuniętych plikach sklepu (P-14). Sprawdzone dwa razy, niezależnie. |
| M-4 | **Podniesienie wersji narzędzi jest prowadzone za rękę.** | Playwright 1.62 → 1.66.1, pytest 9.1 → 9.2, pytest-playwright 0.9 → 0.10: 3 czerwone testy na ok. 840, każdy mówi, co i gdzie zmienić. |
| M-5 | **Dziennik mówi, co się stało, na jakim elemencie, skąd i jak długo.** Nowa strona dostaje to bez żadnej pracy. | Sześć wywołanych awarii wyjaśnionych z plików przebiegu (przy awariach sieci potrzebny był też `trace.zip`, P-09). Koszt ok. 1 ms na akcję. |
| M-6 | **Zły start kończy się od razu i czytelnie.** Literówka w `FW_*`, nieznane środowisko, brak pliku i nieczynna aplikacja dają jeden komunikat i kod 4 zamiast lawiny błędów. | Każdy przypadek wywołany osobno, przez kilka agentów. |
| M-7 | **Wpięcie w pytest jest odporne.** Zabity proces, przerwanie, uruchomienie z innego katalogu, losowa kolejność i sześć dodatkowych wtyczek nie psują przebiegu ani raportu. | Wszystkie testy frameworka zielone także na pytest 9.2 z tymi wtyczkami i w losowej kolejności. O nowszym Playwright mówi M-4. |
| M-8 | **Strażnicy przeżywają usunięcie sklepu** i nie robią się po cichu puści. Komunikat podaje plik, linię i zwykle poprawkę. | Po usunięciu przykładu czerwone były tylko miejsca zapowiedziane w rozdziale 11 (wyjątek: P-29). |
| M-9 | **Haki i fixture w `conftest.py` są dobrze pilnowane.** | 13 z 14 celowych uszkodzeń tego pliku wykrytych. |
| M-10 | **Ten sam kod działa na trzech silnikach, a dla SSO są trzy gotowe drogi:** trwały profil, zapisana sesja i certyfikat. | 17 z 17 testów na WebKicie, 17 z 17 na Firefoksie (3 dopiero w powtórce, na obciążonym komputerze). Profil i sesja uruchomione, certyfikat sprawdzony tylko w kodzie. Z prawdziwym serwerem SSO nie próbowano. |
| M-11 | **Przepisy na kod przechodzą strażników po wklejeniu**, a ścieżki i nazwy w regułach są aktualne. | Pięć przepisów wklejonych dosłownie. Skrypt nie znalazł w regułach martwej ścieżki ani nazwy. Wyjątki co do treści: P-03 i zdanie o hasłach (P-02). |
| M-12 | **Rozbudowana baza nie spowalnia pracy z jednym testem.** | Naprzemienne pomiary z minimalnym starterem: różnica w granicach szumu. |

## 4. Problemy

Problem **wysoki** daje fałszywy wynik, ujawnia hasło albo zatrzymuje cały rodzaj projektów. **Średni**
kosztuje czas lub obniża zaufanie w typowej sytuacji. **Niski** to drobiazg albo rzadki przypadek. Rozmiar
naprawy: *XS* to do 10 linii, *S* do kilkudziesięciu linii lub strony tekstu, *M* kilka plików.

| Nr | Waga | Problem | Kogo dotyczy | Rozmiar naprawy |
|---|:---:|---|---|:---:|
| P-01 | **wysoki** | Hasło konta w HTML strony dołączanym do Allure | aplikacje React | XS |
| P-02 | **wysoki** | Hasło trzeciej roli jawne w Allure | każdy z trzecią rolą | XS |
| P-03 | **wysoki** | Szablon strony uczy sprawdzania, które daje fałszywą zieleń | każda SPA | S |
| P-04 | **wysoki** | Otwieranie stron pada, gdy adres ma ścieżkę lub `#` | aplikacje pod wspólnym adresem | XS |
| P-05 | **wysoki** | Brak głównego hasła i zielony wynik | e2e razem z innymi testami | XS |
| P-06 | **wysoki** | `--base-url` po cichu ignorowane | osobny adres dla gałęzi | XS |
| P-07 | średni | Hasło w formularzu API dociera jako `****` | logowanie przez API | XS |
| P-08 | średni | Lista ukrywanych pól tylko po angielsku | aplikacje po polsku i niemiecku, PIN-y | S |
| P-09 | średni | Nie wiadomo, które żądanie padło; konsola drugiej karty przepada | SPA, wiele kart | S |
| P-10 | średni | `expect(page)` bez śladu w dzienniku | SPA | XS |
| P-11 | średni | Wersje V1/V2 sklepu wpisane w bazę | jedna wersja z własnym numerem, trzy wersje, marki | M |
| P-12 | średni | Tylko klient i admin, login musi być e-mailem | systemy firmowe, więcej ról | S |
| P-13 | średni | Brak przepisu na sesję i dane przez API | prawie każdy | S |
| P-14 | średni | Nie opisano, jak pobierać poprawki startera | każda kopia bez historii gita | S |
| P-15 | średni | Po adopcji reguły i dokumenty opisują sklep | każdy po adopcji | S |
| P-16 | średni | Za dużo dokumentacji na start | każdy nowy zespół | S |
| P-17 | średni | 41% kodu bazy w jednym pliku, razem z fixture sklepu | zmieniający bazę | S |
| P-18 | średni | Czekanie na dane i nową kartę: 5 s zamiast 30 s | wolne API | XS |
| P-19 | średni | Strażnik przepuszcza typowe puste asercje | każdy | S |
| P-20 | średni | Testy, których pytest nie uruchamia, bez ostrzeżenia | zespoły z innymi nawykami nazw | XS |
| P-21 | średni | Nazwa testu zatrzymuje testy frameworka | każdy większy zestaw | S |
| P-22 | średni | Znane błędy (`xfail`) liczone jako pominięte | kto oznacza znane błędy | XS |
| P-23 | średni | `--device` nie działa z oknem | testy widoku mobilnego | S |
| P-24 | średni | Język i strefa zależne od maszyny | daty, kwoty, wiele języków | XS |
| P-25 | średni | Strażnik przypadków zna tylko prefiks i wersje sklepu | kto zachowa format przypadków | S |
| P-26 | średni | Hook zgłasza zwykłe metody jako zmyślone | praca z agentem w Cursorze | S |
| P-27 | średni | Reguły i skille tylko dla Cursora | Claude Code, Copilot | S |

Problemów niskich jest 27, są w tabeli na końcu rozdziału. Żadna z napraw wysokich i średnich nie wymaga
przepisywania istniejących stron i testów.

### Problemy wysokie

#### P-01. W aplikacji React hasło konta trafia jawnie do raportu Allure

- **Gdzie:** `utils/screenshot.py:91` (`attach_page_source`), wywołanie w `tests/conftest.py:2566`.
- **Co się dzieje:** po nieudanym teście framework dołącza do raportu kod HTML strony. React wpisuje wartość
  pola także do HTML, również dla pola typu `password`. Jeśli test padnie, gdy formularz logowania jest
  jeszcze na ekranie, w raporcie jest prawdziwe hasło.
- **Dlaczego wysoki:** README każe publikować z CI tylko folder `allure/`, bo hasło „może być w
  `playwright/`”. Wyciek trafia więc do folderu uznanego za bezpieczny. Gdy padnie usługa logowania, dotyczy
  to każdego testu, który się loguje.
- **Dowód:** powtórzyłem na nietkniętej bazie z prawdziwym React 18 i 19. Załącznik zawiera `<input
  id="password" type="password" value="…hasło…">`. Na zwykłej stronie HTML, a więc i w ShopMock, hasła tam
  nie ma.
- **Naprawa:** przed dołączeniem HTML zamienić na `****` hasła, które framework i tak zapamiętuje przy
  wpisywaniu, w postaci zwykłej i zakodowanej dla HTML (`&` jako `&amp;`, `"` jako `&quot;`). Kilka linii i
  test z hasłem, które ma takie znaki. Prototyp usunął wszystkie trafienia. **Warto, jako pierwsze.**

#### P-02. Hasło trzeciej roli, dodanej według README, trafia jawnie do Allure

- **Gdzie:** `config/env_model.py:58-73`, przepis w `README.md:836`, reguła `config-settings.mdc:47`.
- **Co się dzieje:** hasła chroni klasa `Secret`, ale `Environment` owija nią tylko dwa pola wymienione z
  nazwy: klienta i admina. README każe dla nowego klucza dodać pole i jedną linię, o ochronie nie wspomina.
  Reguła dla agenta twierdzi wręcz, że `Environment` „sam owija hasła”.
- **Kogo dotyczy:** każdej aplikacji z trzecią rolą (manager, audytor, wsparcie).
- **Dowód:** powtórzyłem krokiem logowania samego frameworka. Hasło klienta: `****`, hasło managera: jawne w
  wynikach Allure. Tak samo wyszło czterem agentom, a żaden strażnik nie zaprotestował.
- **Naprawa:** owijać w pętli każde pole, którego nazwa kończy się na `_password` (4 linie), dopisać zdanie
  w README i poprawić regułę. Po zmianie 0 trafień, testy frameworka zielone. **Warto.**

#### P-03. Szablon strony uczy sprawdzania, które w SPA daje fałszywie zielone testy

- **Gdzie:** `CONTRIBUTING.md:137-165` (`is_empty`, `has_recommendation`) i zasada w `:248`.
- **Co się dzieje:** szablon czeka tylko na tytuł strony, a potem od razu liczy elementy. W SPA tytuł
  pojawia się przed danymi, więc na jeszcze pustej liście odpowiedź brzmi „nie ma”. Test „element jest” pada
  losowo, a test „elementu już nie ma” przechodzi zawsze.
- **Kogo dotyczy:** każdego projektu na React, Angular lub Vue. Szablon trafia do każdej nowej strony.
- **Dowód:** szablon skopiowany dosłownie, dane po 0,05–1 s: 0 z 8 poprawnych odpowiedzi. Moja próba:
  usuwanie, które niczego nie usuwa, i zielony test `not has_task(...)`. Repozytorium samo nazywa ten wyścig
  wadą (`INTENTIONAL_DECISIONS` §44), ale tylko dla metod `get_*`.
- **Naprawa:** jedna linia w szablonowym `wait_until_loaded()`: po tytule poczekać na listę albo na stan
  pusty. Daje 8 z 8 przy każdym opóźnieniu i nie szkodzi stronom z serwera. Do tego krótki rozdział
  „Aplikacja SPA”, a w nim wyjątek: jeśli aplikacja pokazuje „brak wyników” już w trakcie ładowania, trzeba
  poczekać, aż zniknie wskaźnik ładowania. Stron sklepu nie trzeba ruszać. **Warto.**

#### P-04. Otwieranie stron nie działa, gdy adres aplikacji ma ścieżkę

- **Gdzie:** `core/base_page.py:351` (`navigate_to_and_wait`).
- **Co się dzieje:** strona otwiera się poprawnie, ale metoda porównuje adres z samym `PATH`, bez ścieżki z
  `APP_URL`. Przy `https://host/app` zawsze zgłasza błąd. Tak samo przy trasach z `#` (`/#/zadania`).
- **Kogo dotyczy:** aplikacji wystawionych pod wspólnym adresem firmowym i starszych SPA.
- **Dowód:** `Navigation landed on '/app/tasks', expected '/tasks'`. Powtórzyłem, wcześniej trafiły na to
  niezależnie dwa agenty.
- **Różnica zdań:** dwa agenty oceniły problem jako wysoki, dwa jako średni, bo błąd jest głośny i da się go
  obejść, wpisując `/app` do `PATH`. Zostawiam „wysoki”: to błąd w kodzie bazy, zatrzymuje pierwszy test, a
  obejście psuje się, gdy środowiska mają różne ścieżki.
- **Naprawa:** jedna linia i test jednostkowy. Po zmianie przeszło 16 z 16 kombinacji adresów. Przy trasach
  z `#` warto porównywać też część po `#`, inaczej przekierowanie na `/#/login` wyjdzie dopiero po 30 s.
  **Warto.**

#### P-05. Brak głównego hasła daje zielony wynik, gdy obok e2e są inne testy

- **Gdzie:** `tests/conftest.py:1795`, `:2648`, `:2698`.
- **Co się dzieje:** bez `TEST_PASSWORD` wszystkie testy e2e są pomijane. Framework zamienia taki przebieg
  na błąd (kod 4), ale tylko wtedy, gdy nie wykonał się **żaden** test. Wystarczy jeden zielony test innego
  rodzaju, a cały przebieg kończy się kodem 0.
- **Kogo dotyczy:** projektów, które w jednym przebiegu łączą e2e z testami API lub frameworka. Ujawnia się
  przy przemianowanym sekrecie w CI, czyli dokładnie wtedy, gdy zabezpieczenie ma pomóc. Dwufazowy przykład
  CI z README jest bezpieczny, bo jego pierwsza faza bez hasła i tak kończy się kodem 4.
- **Dowód:** moja próba na trzech plikach, bez hasła. Samo e2e: kod 4. Wybór `-m "framework or smoke"` z
  README: 27 zielonych, 3 pominięte, **kod 0**. Dla hasła admina ten przypadek jest już obsłużony.
- **Naprawa:** potraktować tak samo każdy brakujący `TEST_*_PASSWORD`. Kilka linii w istniejącym mechanizmie
  i test. Sprawdzone: ten sam przebieg kończy się kodem 4. Obejmie też dodatkowe role, jeśli projekt pomija
  ich testy tym samym komunikatem (P-12). **Warto.**

#### P-06. Opcja `--base-url` jest po cichu ignorowana

- **Gdzie:** `tests/conftest.py:1762-1806`.
- **Co się dzieje:** `--base-url` to standardowa opcja pytest-playwright. Framework jej nie czyta, więc
  testy idą na adres z `environments.json`, choć nagłówek przebiegu pokazuje adres podany w poleceniu.
- **Kogo dotyczy:** zespołów z osobnym adresem dla każdej gałęzi lub pull requestu. Innego sposobu podania
  adresu z zewnątrz nie ma, trzeba wygenerować plik JSON.
- **Dowód:** moja próba: `--base-url http://127.0.0.1:5999`, a sprawdzany był `http://localhost:5001`.
  Dokumentacja nie wspomina o tej opcji.
- **Naprawa:** jeśli podano `--base-url`, użyć go zamiast `APP_URL`. Jedna mała funkcja, a cztery testy
  frameworka wymagają dopasowania. Sprawdzone. **Warto.**

### Problemy średnie

**Dane wrażliwe i diagnostyka**

- **P-07. Hasło wysłane przez API formularzem dociera jako `****`.** Playwright zamienia wartości `form=` i
  `params=` na tekst, a `Secret` oddaje wtedy gwiazdki. Aplikacja odpowiada „złe hasło”, raport też pokazuje
  `****`, więc przyczyny nie widać. JSON i `multipart` działają poprawnie. Powtórzyłem na własnym serwerze.
  *Naprawa:* 3 linie w istniejącej osłonie żądań i ostrzeżenie w §22.
- **P-08. Lista ukrywanych pól jest tylko angielska i wpisana w kod.** PIN, „Passwort” czy `#haslo` wypisują
  się jawnie w dzienniku i Allure, także w zielonym teście (listę powtórzyłem). Haseł klienta i admina z
  konfiguracji to nie dotyczy, bo chroni je `Secret`. Chodzi o wartości wpisane wprost w testach. *Naprawa:*
  dopisać kilka słów, „pin” jako całe słowo, i dodać ustawienie na własne słowa. Słowa „code” nie dodawać,
  bo zakryłoby kody rabatowe i pocztowe.
- **P-09. Po awarii API nie wiadomo, które żądanie padło, a konsola drugiej karty przepada.** W Allure
  zostaje „status 500” bez adresu (powtórzyłem), a po zawieszonym żądaniu nie ma śladu. Szczegóły są tylko w
  `trace.zip`, którego nie wolno publikować. *Naprawa:* po awarii odczytać z każdej karty `page.requests()`,
  `page.console_messages()` i `page.page_errors()`, które Playwright 1.62 już ma. Adresy zapisywać bez
  parametrów (P-45), a obecny bufor głównej karty zostawić, bo Playwright pamięta tylko ostatnie 200
  komunikatów i 100 żądań.
- **P-10. Dziennik nie widzi `expect(page).to_have_url(...)`** i kilku rzadszych akcji (przeciąganie,
  pisanie z klawiatury). W SPA to podstawowy sposób czekania na zmianę widoku. Powtórzyłem. *Naprawa:* 2
  linie dla `expect(page)`, resztę dopisywać przy pierwszym użyciu.

**Wersje, konta i logowanie**

- **P-11. Wersje V1 i V2 sklepu są wpisane w bazę na stałe.** `CONTRIBUTING.md:483` każe usuwać nieużywane
  wersje. Kto usunie `V1`, nie uruchomi żadnego testu (`INTERNALERROR`, powtórzyłem). Kto usunie tylko `V2`,
  uruchomi testy aplikacji, ale testy frameworka będą czerwone. Nowa wersja lub marka wywołuje fałszywe
  ostrzeżenie, że testy się nie uruchomią. *Obejście:* zostawić obie nazwy i zmienić tylko wartość `V1`;
  sześć testów frameworka z wpisanym `1.0` trzeba wtedy dopasować (powtórzyłem). *Naprawa:* około 10 linii w
  `conftest.py` i własne, próbne wersje w testach frameworka.
- **P-12. Środowisko zna tylko klienta i admina, a login musi być e-mailem.** Login `jkowalski` lub
  `FIRMA\jan` jest odrzucany (powtórzyłem). Brak hasła dodatkowej roli pomija jej testy przy zielonym
  wyniku. *Naprawa:* sprawdzać format tylko wtedy, gdy login zawiera `@`, uogólnić kod 4 (P-05) i dodać
  przepis „jak dodać rolę”: pole, hasło ze zmiennej `TEST_<ROLA>_PASSWORD`, fixture, która bez hasła pomija
  testy. Słownika ról nie budować na zapas.
- **P-13. Brak przepisu „zaloguj raz, użyj sesji” i przygotowania danych przez API.** Każdy test loguje się
  formularzem, a jedyny opisany sposób to ręcznie nagrany plik dla jednego konta. Gotowa sesja jest 3–5 razy
  szybsza. Baza w tym nie przeszkadza: oba wzorce zmieściły się w 25–30 liniach w `tests/e2e/conftest.py`.
  *Naprawa:* jedna strona z dwoma wzorcami do skopiowania, bez nowej warstwy. W przepisie potrzebne jest
  ostrzeżenie: przy zmianie konta `AuthWorkflow` nie zauważy sesji podanej przez własną fixture i czyści
  tylko ciasteczka, a nie `localStorage`.

**Adopcja i aktualizacje**

- **P-14. Nie opisano, jak pobierać poprawki startera.** Z zachowaną historią gita prawdziwa aktualizacja
  nie dała konfliktu w plikach bazy; zostało 66–70 prostych konfliktów na usuniętych plikach sklepu (`git
  rm`). Przy kopii samych plików było około 300 fragmentów do ręcznego scalenia. §19 zakłada właśnie ten
  gorszy wariant („single init commit”). Kopię da się uratować jednym `git merge -s ours`, ale trzeba
  wiedzieć, z którego commitu powstała, a tagów ani listy zmian nie ma. *Naprawa:* akapit w rozdziale 11,
  poprawka §19, tagi i `CHANGELOG.md`.
- **P-15. Po adopcji reguły i dokumenty nadal opisują sklep.** Reguły ładowane zawsze każą brać selektory z
  usuniętego `mock_app/`, to samo podpowiada hook. Rozdział 11 nie wymienia reguł, README, RUNNING,
  polskiego przewodnika ani drugiego domyślnego środowiska w `check_session.py`. *Naprawa:* krok w rozdziale
  11 i kilka zdań w regułach.
- **P-16. Dokumentacja jest za obszerna na start.** Pięć dokumentów ma 65 tys. słów, z czego 44% to archiwum
  decyzji. README od razu kieruje nowy projekt do rozdziału 11, ale najkrótsza ścieżka do własnego testu to
  nadal około 11 tys. słów. *Naprawa:* lista kontrolna na 20–30 linii na początku rozdziału 11, uzasadnienia
  pod nią. Bez przepisywania całości.
- **P-17. 41% kodu bazy jest w jednym pliku, razem z fixture sklepu.** `tests/conftest.py` ma 2822 linie i
  65 funkcji. Korzystać z niego łatwo, zmieniać trudno. *Naprawa:* przenieść pięć fixture sklepu do osobnego
  pliku, np. `tests/shop_fixtures.py`, wczytywanego przez `pytest_plugins`. Sprawdzone: testy frameworka i
  wybrane testy sklepu są zielone. Strażnikowi znaczników trzeba wskazać ten plik, bo czyta fixture tylko z
  `conftest.py`. Pełnego podziału nie robić.

**Synchronizacja, strażnicy, pytest**

- **P-18. Czekanie na dane i na nową kartę ma limit 5 s zamiast 30 s.** Zalecany w szablonie `wait_for` oraz
  przykład z `expect_popup` dziedziczą limit zwykłych akcji. Przy odpowiedzi API po 6 s poprawne testy
  padają (powtórzyłem). *Naprawa:* `expect(...).to_be_visible()` w szablonie, jawny limit w przykładzie,
  zdanie w tabeli.
- **P-19. Strażnik „każdy test może zawieść” przepuszcza typowe puste asercje.** Bez uwagi przechodzą:
  `assert strona.is_page_loaded` (bez nawiasów, zawsze prawda), `get_task_count() > 0`, `is not None` i
  asercja wewnątrz `if` (powtórzyłem). *Naprawa:* wykrywać brak nawiasów i własne liczniki. Około 15 linii,
  0 fałszywych alarmów na przykładzie.
- **P-20. Nikt nie zgłasza testów, których pytest nie uruchamia.** Klasa `ZadaniaTest` zamiast `TestZadania`
  i plik `zadania_test.py` po cichu wypadają z przebiegu (powtórzyłem). Test położony wprost w `tests/` też
  wypada; jeśli używa przeglądarki, zgłosi go strażnik, ale tylko przy `-m framework`. *Naprawa:* strażnik
  nazw plików i klas pod `tests/e2e` (około 10 linii) i ostrzeżenie, gdy zwykły przebieg odrzuca test
  aplikacji leżący wprost w `tests/`.
- **P-21. Sama nazwa testu potrafi dać czerwony wynik.** Framework zgaduje po nazwie, czy test zmienia dane:
  słowo „edit” oznacza dla niego zmianę i wymaga znacznika. Dlatego test, który tylko czyta, np.
  `test_edit_form_shows_current_values`, jest zgłaszany, dopóki nie dostanie nieprawdziwego znacznika albo
  innej nazwy. Błędem są też dwa testy `test_sorting` w różnych plikach (powtórzyłem). *Naprawa:* rozróżniać
  testy po pliku, klasie i nazwie, a przy podejrzanej nazwie tylko ostrzegać.
- **P-22. Znane błędy oznaczone `xfail` widać w podsumowaniu jako pominięte.** Wyglądają tak samo jak testy,
  które się nie wykonały (powtórzyłem). Wynik i kod wyjścia są poprawne. *Naprawa:* jeden warunek, który
  dokumentacja sama podaje w §39.

**Przeglądarka**

- **P-23. `--device` nie działa z oknem, a bez okna udaje telefon na ekranie komputera.** W trybie domyślnym
  (z oknem) nie startuje żaden test, bez okna telefon ma ekran 1920×1080 (powtórzyłem oba). README podaje
  obejście tylko dla trybu bez okna. *Naprawa:* przy `--device` nie nakładać własnego rozmiaru okna. Kilka
  linii i trzy testy do uzupełnienia.
- **P-24. Język i strefa czasowa zależą od maszyny i trybu.** Na tym samym komputerze Chromium bez okna
  zgłasza `pl`, a z oknem `en-US`. Aplikacja z datami lub językiem z przeglądarki pokaże co innego u
  programisty i w CI. *Naprawa:* `FW_LOCALE` i `FW_TIMEZONE`, około 6 linii.

**Szablony dla agentów** (szerzej w rozdziale 5)

- **P-25. Strażnik przypadków testowych odrzuca to, co zaleca skill.** Skill każe w innej aplikacji użyć
  własnego prefiksu, środowiska QA i linku do trackera, a strażnik zna tylko `SM-`, `v1/v2` i pliki lokalne.
  Pliki z innym prefiksem po cichu pomija, dopóki obok leży choć jeden `SM-TC-*`. *Naprawa:* stałe na
  początku pliku i zgłaszanie nierozpoznanych.
- **P-26. Hook zgłasza zwykłe metody jako zmyślone.** Na nietkniętym pliku startera zgłasza
  `.removeprefix(...)` (powtórzyłem), a w testach z datami i API także `.json()`, `.post()`, `.weekday()`.
  Agent dostaje fałszywe polecenie albo uczy się ignorować hook. Hook myli się też w drugą stronę: zmyślone
  `catalog.search()` czy `.sort()` przepuszcza. *Naprawa:* dołożyć metody typów wbudowanych i test „hook
  milczy na plikach startera”, a to ograniczenie opisać. Docelowo sprawdzać tylko obiekty stron.
- **P-27. Reguły i skille działają tylko w Cursorze.** Nie ma `AGENTS.md` ani `CLAUDE.md`, więc agent w
  Claude Code lub Copilocie nie zna żadnej zasady. *Naprawa:* krótki `AGENTS.md`, który wskazuje istniejące
  reguły. Bez przenoszenia plików.

### Problemy niskie

P-28 i P-29 trafią się wielu projektom, ale zostawiam je jako niskie: błąd widać od razu, a naprawa to jedna
linia lub usunięcie dwóch plików. Tabela nie jest pełna, pominąłem kilka drobnych uwag.

| Nr | Problem | Naprawa | Warto? |
|---|---|---|:---:|
| P-28 | **Na świeżym klonie `pytest -m framework` ma jeden czerwony test**, bo nie ma jeszcze `config/environments.json`. To test, który sam dodałem w poprzedniej rundzie (`test_conftest_wiring_units.py:97`). | jedna linia w teście | tak, od razu |
| P-29 | **Dwa pliki w `tests/unit` testują sklep.** Projekt z własnym panelem admina dostaje błąd importu i zestaw frameworka się nie uruchamia (`test_admin_login_idempotency_units.py`, `test_product_stock_predicates_units.py`). Rozdział 11 ich nie wymienia. | usunąć je razem ze sklepem i dopisać to w rozdziale 11 | tak |
| P-30 | **`expect.soft` i `popup.fill("#x", hasło)` omijają ukrywanie haseł.** `page.fill` też, ale jego strażnik już zakazuje; `expect.soft` i innych nazw zmiennych nie widzi. | zakaz `expect.soft` (2 linie) i osłona `Page.fill` | tak |
| P-31 | **Znacznik `browser_context_args` nie działa z trwałym profilem.** Test biegnie bez zadanego języka czy nagłówków i nic o tym nie mówi. | 2 linie w fixture `context` | tak |
| P-32 | **W skillach zostały nazwy z innego projektu.** Nazwa „Model Edge” i jego prefiksy są w dwóch plikach, a wzór linku w `tests/conftest.py:322` prowadzi do repozytorium konkretnej organizacji. | zamienić na neutralne przykłady | tak, przed udostępnieniem |
| P-33 | Z 25 celowych uszkodzeń `BasePage`, fabryki stron i startu przeglądarki 12 przeszło bez alarmu (np. `refresh()`, które nic nie robi). Po usunięciu sklepu nic tych miejsc nie pilnuje. | 10 krótkich testów (64 linie, sprawdzone) | tak |
| P-34 | Nikt nie pilnuje, żeby `core/`, `utils/` i `infrastructure/` nie importowały stron i workflow. Tabela warstw zakazuje tego wprost dla dwóch ostatnich. | ok. 15 linii w istniejącym strażniku | tak |
| P-35 | `.gitignore` pomija tylko `auth.json`. Pliki `auth-admin.json` czy `.auth/admin.json` to żywe sesje i trafiłyby do repozytorium. | dwie linie (`auth*.json`, `.auth/`) | tak |
| P-36 | Strażnik kliknięć podpowiada `_click_and_load` także wtedy, gdy kliknięcie nie ładuje strony. | jedno zdanie w komunikacie | tak |
| P-37 | Zalecane `wait_for_url(f"**{PATH}")` nie przyjmuje adresu z parametrami (`?page=1`). | jedno zdanie w `CONTRIBUTING.md` | tak |
| P-38 | Opisany sposób na nową kartę zostawia navbar na starej. Prostszy, przez `expect_popup` i `PageFactory.create(..., popup.value)`, nie jest pokazany. | kilka linii w opisie | tak |
| P-39 | Lokalizacja nie działa w Firefoksie mimo nadanego uprawnienia. | jedna linia (sprawdzona) | tak |
| P-40 | Wymóg Pythona 3.13 nie wynika z kodu; analiza wskazuje 3.11. | jedna liczba w kilku miejscach, po próbie na 3.11 | tak, po próbie |
| P-41 | Skill do przypadków ma 668 linii (zalecane do 500), uruchamia się tylko po wpisaniu nazwy i nigdzie tego nie napisano. | zdanie w `.cursor/README.md` i w rozdziale 11 | tak, bez skracania |
| P-42 | Brak pustego wzoru historyjki i miejsca na link do zgłoszenia i pytania. Strażnik nie sprawdza, czy krok ma wynik oczekiwany. | plik wzoru, jedna linia w strażniku | tak |
| P-43 | Podgląd `trace.zip` pokazuje kod frameworka zamiast strony, a raport nie mówi, gdzie leży ten plik. | ok. 10 linii i jedna linia logu | przy okazji |
| P-44 | Kategorie Allure mylą brak elementu ze złą wartością. | wzorce, które się wykluczają | przy okazji |
| P-45 | Tokeny z adresu i konsoli przeglądarki trafiają do Allure bez maskowania. | wyciąć wartości tajnych parametrów z adresu | zależy od projektu |
| P-46 | Przykład CI jest tylko fragmentem README, nie ma słowa o `--junitxml` (GitLab, Azure, Jenkins). | zdanie w README, ewentualnie plik zamiast fragmentu | tak |
| P-47 | Kontrola przed commitem uruchamia cały zestaw: 43 s, z czego sami strażnicy 10 s (mój pomiar na wolnym komputerze). | uruchamiać samych strażników, resztę w CI | do wyboru |
| P-48 | Strażnik odrzuca poprawny kod: `raises` zaimportowane z pytest po nazwie i test API z fixture `playwright` w `tests/api`. | po kilka linii | tak, przy testach API |
| P-49 | Fixture na moduł lub sesję nie może użyć `browser_context_args` (`ScopeMismatch`). Działa `browser.new_context(**build_context_args(settings))`, ale nikt tego nie opisał. | dwa zdania w dokumentacji | tak |
| P-50 | Przy kilku `--browser` w jednym poleceniu druga przeglądarka dostaje ustawienia pierwszej. README o tym uprzedza. | kilka linii w jednej fixture | zależy od projektu |
| P-51 | Dwa podfoldery `tests/e2e` z plikiem o tej samej nazwie i bez `__init__.py` zatrzymują zbieranie testów. | zdanie w komunikacie strażnika | tak |
| P-52 | Test `asyncio` po teście przeglądarkowym pada z mylącym komunikatem. To ograniczenie Playwright. | dwa zdania w `RUNNING.md` | tak |
| P-53 | Testy bez przeglądarki poza `tests/unit` wymagają pliku środowisk, a z `-n` także działającej aplikacji. | zdanie w dokumentacji | zależy od projektu |
| P-54 | `--markers` i `--help` zostawiają puste foldery raportów, a plik sesji jest szukany w bieżącym katalogu zamiast w repozytorium. | kilka linii | przy okazji |

## 5. Szablony: historyjki, przypadki, reguły, skille, przepisy

**Czy są poprawne?** W większości tak. Do poprawienia są cztery miejsca: szablon strony (P-03,
najważniejsze), limit czekania w nim (P-18), zdanie o hasłach w regule konfiguracji (P-02) i rada, by usuwać
nieużywane wersje (P-11).

**Czy są optymalne?** Historyjki, reguły i skill do zgłoszeń błędów tak. Skill do przypadków jest za długi
(P-41), a hook zgłasza fałszywe błędy (P-26). W innym projekcie najbardziej przeszkadza to, że zasady ogólne
są wymieszane z faktami o ShopMock.

| Szablon | Poprawny? | Optymalny? | Nadaje się do innego projektu? |
|---|---|---|---|
| **Historyjki** (6) | Tak. Kryteria są mierzalne, jest „Out of scope”. Porównałem z kodem sklepu 275 cytowanych napisów z historyjek i przypadków: wszystkie się zgadzają. | Tak: krótkie i konkretne (140–290 słów). | Tak, jako wzór. Brakuje pustego pliku do skopiowania, miejsca na link do zgłoszenia i na otwarte pytania (P-42). |
| **Przypadki testowe** (15) | Tak. Kończą się odczytem skutku, a gdzie się da, w drugim miejscu aplikacji. | W większości. Tabela przenosi się do trackerów, ale komórki z długimi danymi są nieczytelne (w `SM-TC-001` cały adres i karta w jednym wierszu z `<br>` i `&nbsp;`). | Format tak, strażnik nie (P-25). |
| **Reguły** `.cursor/rules` (5) | Prawie. Ścieżki i nazwy są aktualne, ale `config-settings.mdc` obiecuje ochronę każdego hasła, a działa ona dla dwóch (P-02). | Tak. Krótkie (43–134 linie), zawsze ładowane są tylko dwie, a zasada „bez liczb i numerów linii” chroni przed starzeniem. | Częściowo. Trzy z pięciu opisują sklep, a rozdział 11 o tym milczy (P-15). |
| **Skill: przypadki z historyjki** | Tak. Zasady są mocne: co scalić, co rozdzielić, kiedy przestać i zapytać. | Za długi i zrośnięty ze sklepem (P-41). | Częściowo. Na zmyślonej przychodni zadziałał. Rozdział 11 mówi tylko, kiedy go usunąć, a nie jak dostosować, choć jego ogólne zasady są warte zachowania. |
| **Skill: zgłoszenie błędu** | Tak. | Tak. Pytanie „aplikacja czy test?” na początku jest warte zachowania. | Tak, najłatwiej ze wszystkich. Rozdział 11 niesłusznie nazywa go „ShopMock-specific”. Usunąć nazwy z innego projektu (P-32). |
| **Hook po edycji** | Działa i nie blokuje pracy. | Nie: fałszywe zgłoszenia (P-26). | Po poprawce komunikatu, który odsyła do `mock_app/`. |
| **Przepisy na kod** w `CONTRIBUTING.md` (strona, wersja, komponent, workflow, test) | Dla stron z serwera tak. Dla SPA nie: szablon strony daje fałszywą zieleń (P-03), a strażnicy tego nie widzą. | Dla stron z serwera tak. | Po poprawieniu P-03 i P-18. Reguła o stronach nie odsyła do szablonu, a warto (jedna linia, **po** jego poprawieniu). |

**Co zmienić najpierw:** szablon strony (P-03), potem krok o regułach w rozdziale 11 (P-15), stałe w
strażniku przypadków (P-25), nazwy z innego projektu (P-32) i pusty wzór historyjki (P-42).

**Propozycja pustego wzoru historyjki**, zgodna z obecnym formatem. Nowe są tylko dwa pola: `Tracker` i
`Open questions`.

```markdown
# XX-US-NN - Tytuł

**Applies to:** wersje lub środowiska

**Tracker:** link do zgłoszenia

**As a** kto, **I want** co, **so that** po co.

## Acceptance criteria

- **AC1** — co widzi użytkownik, z dokładnym tekstem z ekranu.

**Out of scope:** czego ta historyjka nie obejmuje.

**Open questions:** pytania do właściciela produktu albo „none”.
```

## 6. Decyzje opisane w dokumentacji: które zmienić, a które się bronią

**Do zmiany.** Uzasadnienie pasuje do sklepu, ale nie do startera, albo się zdezaktualizowało.

| Decyzja | Dlaczego nie wystarcza |
|---|---|
| §19: adopcja to „jeden commit początkowy”, historia nie przechodzi dalej | Właśnie to odcina projekt od tanich aktualizacji (P-14). |
| `CONTRIBUTING.md:248`: `is_*` i `has_*` to natychmiastowe odczyty | Przeczy §44 i w SPA daje fałszywą zieleń (P-03). |
| `CONTRIBUTING.md:483`: nigdy nie zostawiaj nieużywanej wersji | Kod wymaga istnienia `V1` i `V2` (P-11). |
| §22: dziennik i raporty nie zawierają hasła, `Secret` przechodzi przez wszystko bez zmian | Nieprawda dla React (P-01), trzeciej roli (P-02) i formularza API (P-07). |
| §11: Playwright nie umie oddać konsoli po fakcie | Wymagana wersja 1.62 już to umie, a dzięki temu da się prościej naprawić P-09. |
| `conftest.py`: „nic w tym zestawie nie sprawdza `expect(page)`” | Prawda o sklepie, nie o projektach, które przejmą starter (P-10). |
| §36: kod 4 tylko wtedy, gdy nie wykonał się żaden test | Ten sam rozdział uznaje zielony przebieg bez testów za niedopuszczalny, a przebieg mieszany go przepuszcza (P-05). |
| §39: `xfail` wygląda jak pominięty, bo nic go dziś nie używa | Prawda o sklepie. Dokument sam podaje poprawkę (P-22). |

**Bronią się.** Sprawdziłem je pod kątem startera i zostawiłbym bez zmian:

- **Cienki `BasePage`** bez metod dla iframe, uploadu, tabel i stronicowania. W próbach SPA wystarczyły
  zwykłe metody Playwrighta w jednej lub kilku liniach.
- **`trace.zip` poza Allure**, bo zawiera hasło i ciasteczka.
- **Testy frameworka tylko na żądanie** (`-m framework`) i osobno od testów aplikacji.
- **Odrzucanie nieznanych ustawień i kluczy.** Dodanie własnego pola to jedna lub dwie linie, a literówka
  nigdy nie przechodzi po cichu.
- **`mock_app/` w tym samym repozytorium.** Usunięcie przykładu to skasowanie katalogu.
- **`pytest-html` przypięty do 3.2.0.** Działa z najnowszym pytest, a przejście na 4.x nic dziś nie daje.
- **„Jeden test na jeden przypadek”.** Czerwony test wskazuje dokładnie jeden przypadek.

## 7. Czego nie robić

Według zasady „mały zysk, duża zmiana: pomiń”. Większość tych pomysłów ktoś w trakcie analizy zaproponował i
sprawdził.

- **Nie robić z bazy pakietu pip ani wtyczki.** Przy zachowanej historii gita pliki bazy i tak scalają się
  bez konfliktu, a wydzielenie `conftest.py` dotyka 26 odwołań do niego w testach i ponad 100 miejsc w
  dokumentach.
- **Nie dzielić całego `conftest.py`.** Wystarczy wynieść pięć fixture sklepu.
- **Nie budować na zapas słownika ról, klasy klienta API ani metody „kliknij i czekaj na API”.** Wystarczą
  przepisy.
- **Nie traktować każdego `is_*` / `has_*` jako pustej asercji.** Próba dała 5 fałszywych alarmów na dobrych
  testach.
- **Nie uznawać każdego testu z fixture `env` za test przeglądarkowy** (pomysł przy P-20). Testy API też
  biorą z `env` adres i konto, więc strażnik odrzucałby poprawne testy.
- **Nie skracać skilla do przypadków „przy okazji”.** Łatwo zgubić wypracowane zasady. Najpierw potrzebne
  porównanie wyników na tych samych historyjkach.
- **Nie wprowadzać mypy ani masowego formatowania.** Na bazie nie znalazły ani jednego prawdziwego błędu, a
  formatowanie zmieniłoby większość plików.
- **Nie przechodzić na `pytest-html` 4.x** i nie dopisywać kolejnych słów do zgadywania po nazwie testu
  (P-21).

## 8. Plan działania

Kolejność według tego, co najwięcej szkodzi i najmniej kosztuje. „Rozmiar” pochodzi z prototypów na kopiach.

**Etap 1. Zanim ktokolwiek skopiuje starter: hasła i fałszywa zieleń**

| Co | Rozmiar |
|---|---|
| P-01: hasło w kodzie strony | kilka linii i test |
| P-02: ochrona każdego pola `*_password` | 4 linie, test, zdanie w README i w regule |
| P-07: hasło w formularzu API | 3 linie i ostrzeżenie w §22 |
| P-05: kod 4 dla każdego brakującego hasła | kilka linii i test |
| P-06: `--base-url` | kilka linii i test |
| P-04: adres ze ścieżką | 1 linia i test |
| P-03 i P-18: szablon strony i rozdział „Aplikacja SPA” | 1–3 linie w szablonie, ok. strony tekstu |
| P-08 i P-30: lista ukrywanych pól, zakaz `expect.soft`, osłona `Page.fill` | kilkadziesiąt linii i testy |
| P-28 i P-32: czerwony test na świeżym klonie, nazwy z innego projektu | 1 linia i kilka zdań |

**Etap 2. Zanim ruszy pierwszy nowy projekt: łatwiejsza adopcja**

1. Rozdział 11: lista kontrolna na początku (P-16), a w niej reguły, README i RUNNING (P-15), dwa pliki
   testów (P-29) i zachowanie historii gita (P-14). Do tego poprawka §19, tag i `CHANGELOG.md`.
2. Wersje (P-11), format loginu i przepis „jak dodać rolę” (P-12), strażnik kierunku importów (P-34).
3. Fixture sklepu do osobnego pliku (P-17).
4. Stałe w strażniku przypadków (P-25), pusty wzór historyjki (P-42), wzorzec plików sesji (P-35).

**Etap 3. Wygoda na co dzień**

1. Diagnostyka i raport: P-09, P-10, P-22.
2. Strażnicy: P-19, P-20, P-21, P-33, P-48.
3. Przeglądarka: P-23, P-24, P-31.
4. Przepisy: sesja i API (P-13), nowa karta (P-38).
5. Agenci: `AGENTS.md` (P-27), fałszywe zgłoszenia hooka (P-26).

**Etap 4. Gdy pojawi się potrzeba**

Python 3.11 (P-40), plik CI (P-46) i pozostałe problemy niskie. Niezależnie od etapów warto raz uruchomić
przykład CI na Linuksie, bo tego nikt jeszcze nie zrobił.

**Czego się spodziewać:** po etapach 1 i 2 ocena około 7,5. To moja prognoza, nie pomiar.

## 9. Jak to sprawdzono

**Przebieg.** Osiem agentów zbadało osiem obszarów, każdy na własnej, czystej kopii. Osiem następnych
dostało ich wnioski z poleceniem, by je obalić i sprawdzić proponowane poprawki. Z 75 zgłoszeń potwierdzili
w całości 59, częściowo 16, żadnego nie obalili. Sami znaleźli 15 nowych problemów, w tym P-01 i P-07. Z
tych 90 pozycji, po połączeniu powtórzeń i pominięciu kilku drobiazgów, zostały 54 problemy z rozdziału 4.

Wszystkie sześć problemów wysokich i 13 z 21 średnich (oznaczone „powtórzyłem”) powtórzyłem sam na bazie bez
poprawek, a przy P-02 i P-11 po zmianie, którą zaleca dokumentacja. Pozostałe średnie sprawdziłem w plikach
albo opieram na dwóch niezależnych agentach. Gotowy dokument sprawdziły jeszcze trzy inne agenty: z kodem, z
surowymi wynikami i od strony czytelnika. Zgłosiły 62 uwagi, prawie wszystkie uwzględniłem.

**Co uruchomiono**

- cztery pełne adopcje na własnych aplikacjach, w tym SPA z logowaniem, oknami, ramką, wysyłaniem plików i
  nową kartą;
- aktualizację startera w projekcie po adopcji, z historią gita i bez niej;
- 60 celowych uszkodzeń bazy, po jednym naraz;
- testy frameworka na aktualnych i najnowszych wersjach narzędzi, w losowej kolejności i z sześcioma
  dodatkowymi wtyczkami;
- 17 testów przeglądarkowych przykładu na Firefoksie i WebKicie;
- sześć rodzajów awarii i wyszukiwanie haseł we wszystkich plikach po przebiegu;
- skrypt porównujący ścieżki i nazwy z reguł i skilli z kodem.

**Gdzie odszedłem od ocen agentów.** Ocenę dokumentacji obniżyłem z 7 do 6, bo dwa problemy wysokie mają
źródło w jej przepisach, a agenty oceniające dokumentację jednego z nich nie znały. P-04 zostawiłem jako
wysoki mimo podzielonych zdań, a P-12, P-14 i P-17 jako średnie, choć część agentów dała niższą wagę. P-47
obniżyłem do niskiego: agenty mierzyły 58–201 s na obciążonym komputerze, ja na prawie wolnym 43 s. P-30
obniżyłem, bo główną drogę (`page.fill`) strażnik już zakazuje. P-50 obniżyłem, bo README wprost mówi „jedna
przeglądarka na przebieg”, a P-31, bo połączenie trwałego profilu z tym znacznikiem jest rzadkie.

**Sprostowania do poprzedniego raportu** (`framework_review_2026-12-26_po_poprawkach.md`)

- Napisałem, że hasło zostaje tylko w `trace.zip`. To prawda dla ShopMock. W aplikacji React jest też w
  Allure (P-01).
- Napisałem, że świeża instalacja kończy się na zielono. Moje kopie miały już plik środowisk. Na prawdziwym
  świeżym klonie jeden test frameworka jest czerwony, i to test, który sam dodałem (P-28).
- Problem N-01 („`has_*` nie czekają”) opisałem jako jeden z pozostałych. Dla startera jest wysoki, bo tkwi
  w szablonie (P-03).

**Czego nie sprawdzono**

- Linux, macOS i prawdziwy serwer CI. Wnioski o nich pochodzą tylko z kodu.
- Python 3.11 i 3.12. Wniosek z P-40 opiera się na analizie kodu i próbie na Pythonie 3.10, w którym trzeba
  było dostarczyć zastępniki `StrEnum` i `Self`, dostępnych dopiero od 3.11.
- Prawdziwe SSO i certyfikat klienta.
- Cursor, Copilot i Claude Code na żywo. Hook uruchamiano ręcznie, z danymi w kształcie z dokumentacji.
- Prawdziwa, duża aplikacja React lub Angular. Próby SPA robiono na małych aplikacjach, a hasło w HTML na
  prawdziwej bibliotece React.
- Import przypadków do Jiry, Azure DevOps i TestRail oraz wygląd raportu Allure (oglądano pliki wyników).
- Aktualizacja projektu po miesiącach własnych zmian w bazie. Konfliktów może być wtedy więcej.

## Załącznik. Mapa bazy

| Plik | Linii (w tym kodu) | Rola | Dla nowego projektu |
|---|:---:|---|---|
| `core/base_page.py` | 714 (316) | otwieranie stron, czekanie, okna dialogowe, karty, pobieranie | zostaje bez zmian |
| `core/page_factory.py` | 143 (73) | wybór strony dla wersji aplikacji | zostaje bez zmian |
| `core/types.py` | 39 (9) | lista wersji i przeglądarek | własne wersje (uwaga na P-11) |
| `config/settings.py` | 644 (184) | 38 ustawień, prawie wszystkie przez `FW_*` | zostaje, można dopisać pole |
| `config/env_model.py` | 141 (82) | adres, wersja i konta środowiska | zostaje; kolejna rola wymaga zmian (P-02, P-12) |
| `infrastructure/action_logging.py` | 1014 (458) | dziennik akcji, kroki Allure, ukrywanie haseł | zostaje; lista tajnych słów do uzupełnienia (P-08) |
| `infrastructure/browser_manager.py` | 479 (159) | start przeglądarki, okno, SSO | zostaje bez zmian |
| `utils/` (5 plików) | 477 (182) | zrzuty i HTML do raportu, `Secret`, bezpieczne selektory, tekst, kwoty | zostaje bez zmian |
| `tests/conftest.py` | 2822 (1139) | 14 haków i 17 fixture; 5 fixture i domyślne `--env` należą do sklepu | wymienić części sklepu |
| `pages/versions/__init__.py` | 92 (31) | wczytywanie nadpisań wersji | zostaje, nawet pusty |
| `check_session.py` | 296 (146) | sprawdzenie zapisanej sesji | wskazać własną stronę i środowisko |
| **Razem baza** | **6861 (2779)** | | |
| `tests/test_*.py` (10 plików) | 2974 (1938) | strażnicy | zostają, trzy wymagają własnych nazw |
| `tests/unit/` (34 pliki testów) | 9213 (6021) | testy frameworka | zostają, dwa usunąć ze sklepem (P-29) |
