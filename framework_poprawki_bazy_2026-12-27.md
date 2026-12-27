# Poprawki bazy frameworka, 2026-12-27

Ten dokument zamyka analizę `framework_analiza_bazy_2026-12-27.md` (ocena 6,4). Numery P-01 do P-54 to
problemy z tamtego dokumentu. „§” z numerem to punkt w `INTENTIONAL_DECISIONS.shared.md`, a „rozdział 11”
to rozdział 11 w `CONTRIBUTING.md`, czyli instrukcja przejęcia startera. Słowa „baza”, „strażnik”, „hook”,
„skill”, „SPA” i „kod 4” wyjaśnia słowniczek na początku analizy.

## 1. Najkrócej

- **Naprawione: 52 z 54 problemów**, w tym wszystkie sześć poważnych (P-01 do P-06). Jeden jest naprawiony
  częściowo, a jeden zostaje (rozdział 2). Pięć ostatnich (P-40, P-44, P-45, P-47, P-54) doszło po Twoich
  decyzjach.
- **Moje propozycje z analizy, rozpisane na konkretne zmiany, nie były gotowe do wdrożenia.** Zanim cokolwiek
  zmieniłem, sześć agentów sprawdziło je na kopiach. Z 50 ocenionych 22 były dobre bez zmian, 26 wymagały
  korekty, a 2 były błędne (rozdział 4).
- **Gotowe zmiany sprawdziły w dwóch rundach nowe agenty, które nie brały udziału w pracy.** W pierwszej sześć
  agentów zgłosiło 46 uwag, w tym 2 poważne. W drugiej dwa agenty obejrzały same poprawki do tych uwag i
  zgłosiły 9 drobniejszych, żadnej poważnej. Tak samo sprawdzone są późniejsze poprawki. P-40, P-44, P-47 i P-54:
  12 uwag, żadnej poważnej. Ukrywanie tokenów (P-45): 13 uwag, w tym 4 poważne, dlatego przebudowałem je od nowa.
  Zasadne uwagi poprawiłem, a kilka rzadkich przypadków opisałem jako ograniczenie (rozdział 2).
- **Testy po wszystkim:** 1049 testów frameworka i 116 testów przeglądarkowych na obu wersjach sklepu, wszystkie
  zielone. Testy frameworka przechodzą też na Pythonie od 3.11 do 3.15, a przeglądarkowe w Firefoksie i WebKicie
  (szczegóły w rozdziale 7).
- **Rozmiar:** 65 plików. W kodzie bazy przybyły 524 linie, a ubyło 311. Reszta to testy i dokumenty.
- **Wszystko jest w jednym commicie** na gałęzi `poprawki-po-przegladzie`, razem z poprawkami z poprzednich rund.
  Nic nie zostało wypchnięte na serwer.

## 2. Czego nie naprawiłem i dlaczego

| Nr | Problem | Dlaczego zostaje |
|---|---|---|
| P-50 | Przy kilku `--browser` w jednym poleceniu druga przeglądarka dostaje ustawienia pierwszej | README wprost każe uruchamiać jedną przeglądarkę na przebieg. Zmiana dotyka fixture, od której zależy każdy test. Wrócić, gdy ktoś naprawdę tego potrzebuje. |
| P-43 (część) | Podgląd `trace.zip` pokazuje kod frameworka zamiast strony | Pominięte zgodnie z Twoją decyzją: trzeba by ingerować we wnętrze Playwrighta. Dziennik podaje już folder, w którym leży `trace.zip`. |

### Hasła i tokeny: jak to teraz działa (P-01, P-45)

Wcześniej ukrywałem hasła w każdym miejscu z osobna i zawsze jakieś zostawało. Teraz wszystko, co przebieg
zostawia po sobie, przechodzi przez jedną z trzech bramek: wpis do dziennika, wynik Allure tuż przed zapisem i raport
pytest. Dlatego chronione są też kroki, logi i asercje, które dopisze nowy projekt. Znikają hasła z konfiguracji,
teksty wpisane w pola haseł i tokeny w adresach (`?token=…`, `?api_key=…`, długie `?code=…`, tokeny JWT).

### Znane granice tego, co naprawiłem

- **Hasła i tokeny (P-01, P-45).** Zostają na zrzucie ekranu, na nagraniu i w `trace.zip`. Token bez rozpoznawalnej
  nazwy, np. w ścieżce `/reset/<token>`, trzeba zgłosić w teście osobną linią: `Secret(token)`. Pełna lista jest w §22.
- **Puste asercje (P-19).** Strażnik nie zgłasza `is not None` ani asercji schowanej w `if`. Takie zapisy
  bywają poprawne, więc dawałby fałszywe alarmy. Metodę, która sprawdza konkretną liczbę, nazwij `has_…_count(3)`:
  inną nazwę, np. `shows_count(3)`, uzna za pustą asercję.
- **Testy, których pytest nie uruchamia (P-20).** Strażnik nie widzi klasy o złej nazwie, która testy tylko
  dziedziczy.
- **Dziennik (P-10).** Przeciągania i pisania klawiaturą nadal w nim nie ma. Dopisać przy pierwszym użyciu.
- **Hook (P-26).** Przepuści zmyśloną metodę, jeśli jej nazwa istnieje gdzie indziej, np. `search()`. Może też
  niesłusznie zgłosić rzadszą metodę Playwrighta wywołaną przez obiekt strony, np.
  `catalog.page.bring_to_front()`. Tylko zgłasza, niczego nie blokuje.
- **Dokumentacja i `conftest.py` (P-16, P-17).** Dodałem listę kontrolną i wyniosłem fixture sklepu. Samych
  dokumentów nie skracałem, a pliku nie dzieliłem na części: dużo zmian, mały zysk.
- **Kategorie Allure (P-44).** Grupują po treści błędu. `assert strona.has_…()` trafia do „złej wartości”, choć
  może oznaczać brak elementu, bo komunikat tego nie zdradza. Opisuje to tabela w `RUNNING.md`, rozdział 4.1.

## 3. Co polecam dalej

W tej kolejności:

1. **Przejrzyj zmiany i scal gałąź do `main`**, bo stamtąd projekty pobierają aktualizacje.
   Potem oznacz wersję tagiem, np. `v1.0`. Listę zmian projekty już mają: `CHANGELOG.md`.
2. **Uruchom raz testy na Linuksie.** To jedyna duża rzecz, której nie sprawdziłem. Są dwie drogi:
   - przykład CI z README na Twoim serwerze,
   - Docker na tym komputerze. Najpierw musisz zaakceptować jego umowę licencyjną: 22.10.2022 została odrzucona i
     od tamtej pory Docker nie działał. To decyzja prawna, więc nie podjąłem jej za Ciebie. W ustawieniach trzeba
     też wyłączyć silnik WSL 2, którego system nie ma. Zostaje wtedy Hyper-V, który jest włączony.
3. **Zrób pilotaż na jednej prawdziwej aplikacji**, najlepiej SPA, zanim starter dostaną wszystkie zespoły.
   Próby były na małych aplikacjach. Niech pilot zapisuje każde miejsce, w którym instrukcja zawiodła.
4. **Nie dokładaj niczego na zapas.** Baza ma już dużo mechanizmów. Następny dodaj dopiero wtedy,
   gdy poprosi o niego drugi projekt. To samo dotyczy skracania skilla do przypadków testowych (P-41).

Kolejny pełny przegląd tego samego kodu polecam dopiero po pilotażu. Teraz więcej powie prawdziwy projekt niż
następna runda agentów.

## 4. Co było nie tak w moich propozycjach

Najważniejsze przypadki. Wdrożone tak, jak je zapisałem, nie działałyby w pełni albo dodałyby nowy błąd.

| Nr | Co proponowałem | Co wykazała próba | Co jest teraz |
|---|---|---|---|
| P-28 | Poprawić jedną linię w teście | Test znów padał, gdy projekt wpisał własne nazwy środowisk | Skrypt sprawdza ustawienia, zanim sięgnie po plik środowisk |
| P-37 | Dopisać radę: gwiazdka na końcu wzorca w `wait_for_url` | Taki wzorzec odrzuca `/tasks?next=/a/b`, a przyjmuje `/tasks-archive` | Instrukcja mówi, kiedy tę linię pominąć |
| P-01 | Wyciąć hasło z HTML strony | To samo hasło było też w treści błędów, w konsoli i w błędach API | Ukrywanie obejmuje wszystkie te miejsca |
| P-03 | Czekać na pierwszy wiersz albo na pusty stan | Aplikacje, które pusty stan tylko chowają, zatrzymywały test do końca limitu | Szablon czeka na pierwszy *widoczny* element |
| P-09 | Po awarii odczytać listę żądań | Odrzucone żądanie wyglądało jak brak odpowiedzi | Dodane nasłuchiwanie, które podaje przyczynę |
| P-17 | Osobny plik wczytywany jedną linią | Po usunięciu pliku zapomniana linia zatrzymuje każdy przebieg | `tests/e2e/conftest.py`, czyli miejsce przewidziane przez pytest |
| P-23 | Nie nakładać rozmiaru okna | Z trwałym profilem `--device` padało zawsze, z innego powodu | Działa z oknem, bez okna i z profilem |
| P-21 | Przy podejrzanej nazwie tylko ostrzegać | Ostrzeżenie zostawałoby w każdym przebiegu na zawsze | Znacznik `read_only` dla testu, który tylko czyta |
| P-26 | Dopisywać metody do listy i pilnować tego testem | Lista nie ma końca, a test byłby czerwony w cudzym projekcie | Zmyślonych metod hook szuka tylko w `tests/e2e` i pomija obiekty Playwrighta |
| P-45 | Ukrywać tokeny po nazwie parametru w miejscach, w których framework wypisuje adres | Token nadal trafiał do Allure i do dziennika, także w zielonych testach, a z niektórych haseł znikała tylko część znaków | Trzy bramki, przez które przechodzi wszystko, co przebieg zapisuje |
| P-14 | Pobierać zmiany przez `git merge` | Po scaleniu metodą „squash” każda następna aktualizacja powtarza wszystkie konflikty | Instrukcja tego zakazuje i mówi, co zrobić z kopią bez historii |

## 5. Co zauważysz od razu

Pełna lista, razem z tym, co ma zrobić projekt już używający startera, jest w `CHANGELOG.md`. Najważniejsze:

- Przebieg, który pominął testy z braku hasła, kończy się **kodem 4**, nawet gdy inne testy przeszły. Jeśli nie
  chcesz uruchamiać części testów, wyklucz je w poleceniu, np. `-m "not admin"`.
- `--base-url` **naprawdę zmienia adres**. Dotąd był ignorowany.
- `xfail` i `xpass` mają własne liczniki.
- Fixture logowania sklepu są w `tests/e2e/conftest.py`, a nie w `tests/conftest.py`.
- Strażnicy zgłaszają więcej: brak `()` w asercji, `get_…_count() > 0` jako jedyne sprawdzenie i pliki, których
  pytest nigdy nie uruchomi.
- Raport Allure ma **nowe kategorie**: „Application or browser failed”, „Element or page not there in time” i
  „Wrong value or state”.
- Commit bez testów frameworka: `git commit-skiptests -m "..."`. Skrót włącza się raz na klon, a dla commitów z
  PyCharma jest osobne ustawienie: `CONTRIBUTING.md`, rozdział 9.
- W dzienniku i raportach zamiast haseł i tokenów widać `****`, także w Twoich własnych krokach i asercjach.

## 6. Stan wszystkich problemów

✅ naprawione, 🟡 częściowo, ⬜ zostawione

| Nr | Problem | Stan | Jak jest teraz |
|---|---|:---:|---|
| P-01 | Hasło w HTML strony (React) | ✅ | Hasła z konfiguracji i wpisane w pole hasła znikają ze wszystkiego, co zostawia przebieg |
| P-02 | Hasło trzeciej roli jawne w Allure | ✅ | Chronione jest każde pole `*_password` środowiska |
| P-03 | Szablon strony daje fałszywą zieleń | ✅ | Szablon czeka na tytuł, a potem na dane albo pusty stan. Nowy rozdział 12 o SPA |
| P-04 | Adres ze ścieżką lub `#` | ✅ | Działają `https://host/app`, `/#/zadania`, parametry i polskie litery |
| P-05 | Brak hasła i zielony wynik | ✅ | Gdy test został pominięty z braku dowolnego `TEST_…_PASSWORD`, przebieg kończy się kodem 4 |
| P-06 | `--base-url` ignorowane | ✅ | Zastępuje adres z `--env`, także przy `-n` |
| P-07 | Hasło w formularzu API jako `****` | ✅ | Serwer dostaje prawdziwą wartość, raport pokazuje `****` |
| P-08 | Ukrywane pola tylko po angielsku | ✅ | Doszły słowa polskie i niemieckie, `one-time-code` i „pin” jako całe słowo. Osobnego ustawienia nie ma: własne słowo dopisuje się do `_SECRETS` w `infrastructure/action_logging.py` |
| P-09 | Nie wiadomo, które żądanie padło | ✅ | Po awarii raport zawiera z każdej otwartej karty konsolę, błędy i nieudane żądania z adresem |
| P-10 | `expect(page)` bez śladu | ✅ | Jest w dzienniku i w krokach Allure |
| P-11 | Wersje V1 i V2 wpisane w bazę | ✅ | Wersje wpisuje się w `core/types.py`, a nowy znacznik wersji także w `pytest.ini`. Własną listę ma tylko strażnik przypadków. Reszta bazy nie wymaga zmian |
| P-12 | Dwie role, login musi być e-mailem | ✅ | Login bez `@` działa. Nowa rola to dwa pola i zmienna z hasłem, jest przepis |
| P-13 | Brak przepisu na sesję i dane przez API | ✅ | Przepis w rozdziale 5 `CONTRIBUTING.md` |
| P-14 | Nie opisano pobierania poprawek startera | ✅ | Krok 7 rozdziału 11 i `CHANGELOG.md`. Tag dodajesz Ty |
| P-15 | Dokumenty po adopcji opisują sklep | ✅ | Krok 5 rozdziału 11. Reguły nie wymagają już `mock_app/` |
| P-16 | Za dużo dokumentacji na start | ✅ | Lista kontrolna na jedną stronę na początku rozdziału 11 |
| P-17 | Fixture sklepu w pliku bazy | ✅ | Przeniesione do `tests/e2e/conftest.py` |
| P-18 | Limit 5 s zamiast 30 s | ✅ | Szablon i przykłady czekają 30 s. Tabele mówią, co ma limit 5 s |
| P-19 | Puste asercje przechodzą | ✅ | Strażnik widzi brak `()`, liczniki `> 0` i warunki połączone przez `and` |
| P-20 | Testy, których pytest nie uruchamia | ✅ | Zgłasza je strażnik. Zwykły przebieg ostrzega o teście aplikacji w złym folderze |
| P-21 | Nazwa testu daje czerwony wynik | ✅ | Znacznik `read_only`. Ta sama nazwa w dwóch plikach jest dozwolona |
| P-22 | `xfail` liczone jako pominięte | ✅ | Osobny licznik |
| P-23 | `--device` nie działa z oknem | ✅ | Działa w Chromium z oknem, bez okna i z trwałym profilem, z ekranem telefonu. Firefox nie obsługuje trybu mobilnego |
| P-24 | Język i strefa zależą od maszyny | ✅ | `FW_LOCALE` i `FW_TIMEZONE` |
| P-25 | Strażnik przypadków zna tylko sklep | ✅ | Prefiks, wersje i zestawy to stałe na początku pliku. Link może prowadzić do trackera |
| P-26 | Hook zgłasza zwykłe metody | ✅ | Nie zgłasza metod Pythona, odpowiedzi API ani wywołań na `page` |
| P-27 | Reguły tylko dla Cursora | ✅ | `AGENTS.md` prowadzi innych agentów do tych samych reguł |
| P-28 | Czerwony test na świeżym klonie | ✅ | Zielono także bez pliku środowisk |
| P-29 | Dwa pliki testów dotyczą sklepu | ✅ | Są na liście do usunięcia razem ze sklepem |
| P-30 | `expect.soft` omija ukrywanie haseł | ✅ | Zakazane w workflow i testach e2e, a jego błędy też są czyszczone. Zostaje jedno: hasło wpisane zwykłym tekstem przez `popup.fill("#x", …)` nie jest zapamiętywane (§22) |
| P-31 | Znacznik `browser_context_args` i profil | ✅ | Działa z trwałym profilem |
| P-32 | Nazwy z innego projektu w skillach | ✅ | Zastąpione neutralnymi. Link do repozytorium w `tests/conftest.py` zostaje, jego zmiana jest na liście kontrolnej |
| P-33 | Luki w testach `BasePage` | ✅ | Testy pomocników, fabryki stron i startu przeglądarki |
| P-34 | Nikt nie pilnuje kierunku importów | ✅ | Strażnik: baza nie importuje stron, workflow ani testów |
| P-35 | Pliki sesji mogły trafić do repozytorium | ✅ | `.gitignore` obejmuje `auth*.json` i `.auth/` |
| P-36 | Mylący komunikat strażnika kliknięć | ✅ | Mówi, co zrobić, gdy kliknięcie nie ładuje strony |
| P-37 | `wait_for_url` i parametry | ✅ | Opisane, kiedy pominąć |
| P-38 | Nowa karta | ✅ | Prostszy przykład w README |
| P-39 | Lokalizacja w Firefoksie | ✅ | Działa, sprawdzone w Firefoksie 153: z uprawnieniem strona dostaje pozycję, bez niego odmowę |
| P-40 | Wymóg Pythona 3.13 | ✅ | Wystarczy 3.11. Sprawdzone na 3.11, 3.12, 3.13, 3.14 i 3.15 |
| P-41 | Jak uruchomić skill do przypadków | ✅ | Opisane w `.cursor/README.md`. Skilla nie skracałem, nadal ma 670 linii (rozdział 3, punkt 4) |
| P-42 | Brak wzoru historyjki | ✅ | `test-cases/stories/TEMPLATE.md`. Każdy krok musi mieć wynik oczekiwany |
| P-43 | `trace.zip`: gdzie leży i co pokazuje | 🟡 | Dziennik podaje folder. Reszta pominięta, rozdział 2 |
| P-44 | Kategorie Allure mylą brak elementu ze złą wartością | ✅ | Każda awaria trafia do dokładnie jednej grupy. Trzy są nowe: awaria aplikacji lub przeglądarki, brak elementu lub strony na czas, zła wartość. Resztę, np. błąd w kodzie testu, Allure zbiera w swoich dwóch. Działa w Allure 2 i 3 |
| P-45 | Tokeny z adresów | ✅ | Znikają z dziennika i raportów po nazwie parametru. Własną nazwę dopisuje się w `utils/secret.py` |
| P-46 | Brak słowa o `--junitxml` | ✅ | Akapit w README. Gotowego pliku CI nie dodałem, przykład jest nadal w README |
| P-47 | Kontrola przed commitem trwa długo | ✅ | Działa jak dotąd, ale testy frameworka można pominąć: `git commit-skiptests` |
| P-48 | Strażnik odrzuca poprawny kod | ✅ | Przyjmuje `raises` importowane po nazwie i fixture `playwright` w `tests/api` |
| P-49 | Fixture na moduł lub sesję | ✅ | Opisane |
| P-50 | Kilka `--browser` naraz | ⬜ | Rozdział 2 |
| P-51 | Podfoldery bez `__init__.py` | ✅ | Opisane w `CONTRIBUTING.md` i w komunikacie strażnika |
| P-52 | Test `asyncio` po przeglądarkowym | ✅ | Opisane w README |
| P-53 | Testy bez przeglądarki poza `tests/unit` | ✅ | Opisane w RUNNING |
| P-54 | Puste foldery i ścieżka sesji | ✅ | `--markers` i `--help` nie tworzą pustych folderów. Względna ścieżka z `FW_STORAGE_STATE` liczy się od repozytorium, skądkolwiek uruchomisz pytest |

## 7. Jak to sprawdziłem

Zmiany powstały na kopii. Do repozytorium trafiły dopiero po wszystkich próbach.

| Próba | Wynik |
|---|---|
| Testy frameworka na świeżej kopii, z plikiem środowisk i bez niego | 1049 zielonych i 7 pominiętych, w obu przypadkach |
| Testy przeglądarkowe sklepu | wersja 1: 40, wersja 2: 76, wszystkie zielone, bez powtórek |
| Projekt bez sklepu: jedna wersja, login bez `@`, adres z `--base-url`, także `-n 2` | 900 testów frameworka i własny test zielone, a bez hasła kod 4 |
| Agent przechodzi rozdział 11 od zera, z własną aplikacją SPA pod `/app` i trzecią rolą | jego testy zielone, a trzy celowo wywołane awarie czerwone i opisane w raporcie |
| Szukanie hasła i dziewięciu tokenów we wszystkim, co zostawia przebieg: 24 testy, najtrudniejsze znaki, także `--tb=long`, `--showlocals`, `-n 2` i powtórki | w 356 i 657 tekstach został jeden ślad: własne `warnings.warn` testu na konsoli |
| Skąd test bierze adres: sześć sposobów podania, szeregowo i z `-n` | 12 z 12 zgodnie z opisem |
| Celowe psucie linii dodanych po recenzjach, po jednej | 121 z 121 wykrytych przez testy, po uzupełnieniu luk |
| Aktualizacja projektu, który powstał jako kopia bez historii gita, z windowsowymi końcami linii | bez rady z instrukcji 52 konflikty, z nią żadnego |
| Inne wersje Pythona (P-40), z najnowszymi bibliotekami | 3.11, 3.12, 3.14 i 3.15: po 960 testów frameworka (tyle ich wtedy było). Ukrywanie haseł i tokenów doszło później i działa na 3.13, a na 3.11 sprawdziłem tylko składnię. Testy przeglądarkowe: 3.11 i 3.15 po 116, 3.12: 40, 3.14: 30. Wszystkie zielone, bez powtórek |
| Firefox 153 i WebKit 26.5 | po 116 testów przeglądarkowych, wszystkie zielone. W WebKicie dwa przeszły za drugim razem, na przeciążonym komputerze. Każdy z nich uruchomiłem potem 8 razy bez powtórek: 16 z 16 zielonych |
| Raport Allure zbudowany w wersji 2 i 3 z 28 rodzajów prawdziwych awarii (P-44) | każda w dokładnie jednej grupie, tak samo w obu wersjach. W Firefoksie i WebKicie podział jest ten sam, z jednym wyjątkiem: Firefox nie zgłasza pobierania, gdy serwer odpowie błędem 500, więc taka awaria trafia do „braku na czas” |
| Commit z pominięciem testów frameworka (P-47) | 11 s zamiast 62 s. Działa dla jednego commita i dla całego klonu, a błąd w szybkich kontrolach nadal zatrzymuje commit |
| Zgodność dokumentów | 289 odnośników, wszystkie działają |

Siedem pominiętych: sześciu nie da się wykonać przy `-n` (uruchomione szeregowo przechodzą), a jeden dotyczy
tylko Linuksa i macOS.

**Czego nie sprawdziłem**

- Linux, macOS i prawdziwy serwer CI (rozdział 3, punkt 2).
- Prawdziwe logowanie jednokrotne i certyfikat klienta.
- Cursor, Copilot i Claude Code na żywo z nowym `AGENTS.md`.
- Duża, prawdziwa aplikacja React lub Angular.

**Skąd wziąłem narzędzia do prób:** Python 3.11, 3.12, 3.14 i 3.15 z NuGet, Allure z Maven i npm, Java od Adoptium,
Node z nodejs.org, Firefox i WebKit od Playwrighta. Sumy kontrolne Pythona, Allure 2, Javy i Node się zgadzały.
Wszystko trafiło do folderu tymczasowego, w systemie niczego nie instalowałem.
