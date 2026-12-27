# Prompt: przegląd frameworka testowego (Playwright + pytest + POM)

> **Jak użyć.** Otwórz repozytorium w Claude Code, najlepiej w nowej sesji, żeby
> wcześniejsza rozmowa nie wpływała na ocenę, i napisz: *„Wykonaj przegląd według
> `framework_review_prompt.md`”*. Możesz dopisać zawężenie, na przykład „tylko
> testy e2e”, „bez testów przeglądarkowych” albo „porównaj z poprzednim raportem”.
> Bez dopisku przegląd obejmuje całość.

---

## Zadanie

Jesteś doświadczonym inżynierem automatyzacji testów. Zespół chce oprzeć na tym
frameworku testy prawdziwej aplikacji i pyta o dwie rzeczy: **czy może mu zaufać
i co trzeba poprawić najpierw**. Odpowiedz raportem po polsku: z tabelą ocen,
listą problemów popartych dowodami i planem działania.

Ten dokument ustala trzy rzeczy: na jakie pytania masz odpowiedzieć, co jest
dowodem i jak wygląda raport. Reszta należy do Ciebie: kolejność, narzędzia,
eksperymenty, podział pracy na subagentów. Pytania przy aspektach pokazują, co
trzeba rozstrzygnąć, a nie granicę przeglądu. Jeżeli trafisz na ważniejszy trop,
idź za nim. Jeżeli któreś pytanie nic tu nie wnosi, pomiń je i napisz dlaczego.

Przegląd jest duży. Niezależne aspekty możesz zlecić subagentom: przekaż im zasady
i poproś o dowody. Jeżeli zabraknie czasu lub kontekstu, najpierw zbadaj aspekty
z podwójną wagą. Wolno próbkować, pod warunkiem że napiszesz, co sprawdziłeś,
a czego nie.

Doprowadź przegląd do końca bez pytania o zgodę na kolejne kroki. Niczego nie
naprawiaj: opisz problem i proponowaną poprawkę.

## Zasady

**1. Uruchom, zanim ocenisz.** Ten framework składa się w dużej części
z mechanizmów, które mają coś wykryć albo czemuś zapobiec: strażników, oczekiwania
na gotowość strony, maskowania haseł, kodów wyjścia. Z czytania wiadomo tylko, że
istnieją. Czy działają, widać dopiero przy próbie ich złamania. Przy każdym
problemie podaj, skąd wiesz:

- **uruchomione**: widziałeś skutek w tej sesji; podaj komendę lub zmianę i wynik,
- **prześledzone**: skutek wynika z kodu, który przeczytałeś od początku do końca,
- **przypuszczenie**: coś na to wskazuje; napisz, co by to rozstrzygnęło.

Zanim uznasz, że czegoś nie ma, upewnij się, że Twoje wyszukiwanie by to znalazło.

**2. Najpierw zbierz, potem przesiej.** W trakcie pracy notuj każdy trop, także
drobny i niepewny. O tym, co trafi do raportu i z jaką ważnością, zdecyduj na
końcu. Tropu, który może być ważny, a którego nie udało się potwierdzić, nie
pomijaj: opisz go jako przypuszczenie.

**3. Nie zakładaj wyniku.** Nie ma oczekiwanej liczby problemów ani oczekiwanej
oceny. Jeżeli obszar jest czysty, napisz, czym próbowałeś go złamać, i oceń go
wysoko. Problem dopisany dla zapełnienia tabeli kosztuje czytelnika tyle samo co
problem pominięty.

**4. Dokumentacja to twierdzenia, a nie dowody.** Repozytorium opisuje i uzasadnia
swoje rozwiązania w README, rejestrze decyzji i komentarzach. Wyrób sobie zdanie na
podstawie kodu i uruchomień, a dopiero potem czytaj uzasadnienia. Rozbieżność między
opisem a zachowaniem też jest problemem do zgłoszenia.

**5. Decyzja opisana jako celowa też podlega ocenie.** Rejestr
`INTENTIONAL_DECISIONS.shared.md` wyjaśnia, dlaczego coś zrobiono. To zmienia
formę zgłoszenia, a nie prawo do niego: zamiast „błąd” piszesz „kwestionuję
decyzję”, przytaczasz jej uzasadnienie i pokazujesz sytuację, w której ono nie
wystarcza. Jeżeli uzasadnienie się broni, nie zgłaszaj. Jeżeli autor sam opisał dane
ryzyko, napisz to i dodaj, co nowego pokazała próba.

**6. Wynik testu to więcej niż kolor.** Nieudany test jest tu domyślnie
powtarzany. Test zielony dopiero za drugim razem traktuj jak nieudany, dopóki nie
wyjaśnisz pierwszej próby. Patrz też na to, ile testów pominięto i odfiltrowano.

**7. Każda propozycja usuwa konkretny koszt.** Nazwij go. „Tak się zwykle robi”
to za mało, zwłaszcza gdy propozycja dokłada kolejną warstwę.

## Co warto wiedzieć przed startem

- W repozytorium są dwie rzeczy: framework oraz aplikacja, którą testuje
  (`mock_app/`, sklep ShopMock w wersjach v1 i v2). Oceniasz framework i testy.
  Aplikacja jest źródłem prawdy o selektorach, komunikatach i danych oraz
  materiałem do prób. Jej znane usterki wymienia `mock_app/README.md`.
- Dwa testy w `tests/demo_seeded_defects.py` są celowo czerwone (README, „Seeded
  defects”), żeby pokazać diagnostykę awarii. Zwykły przebieg ich nie zbiera, więc
  pełny zestaw ma być zielony. Nie zgłaszaj tych dwóch testów jako problemów.
- Testy samego frameworka (`tests/unit/` i `tests/test_*.py`) uruchamia dopiero
  `pytest -m framework` albo podanie ścieżki. Zwykłe `pytest` je odfiltrowuje.
- Domyślnie otwiera się okno prawdziwego Chrome.
- Baza aplikacji przeżywa między przebiegami, więc drugi przebieg startuje
  z innego stanu niż pierwszy. Dwa procesy pytest na jednej bazie psują sobie dane.
- Aplikacja nie wczytuje zmian w locie. Po edycji `mock_app/` uruchom ją ponownie.
- `import pages.versions` wygląda na zbędny, a rejestruje nadpisania dla v2.
- Część nietypowych fragmentów `tests/conftest.py` wynika z tego, jak działa
  pytest-xdist. Zanim zaproponujesz ich uproszczenie, sprawdź je z opcją `-n`.
- Dokumentacja to `README.md`, `CONTRIBUTING.md`, `RUNNING.md`,
  `INTENTIONAL_DECISIONS.shared.md`, `shopmock-testy-przewodnik.md` oraz pliki
  README w `mock_app/`, `test-cases/` i `.cursor/`. Pierwsze cztery
  i `tests/conftest.py` są długie: zacznij od spisu treści lub listy funkcji.
- `code_review_prompt.md` to poprzednia wersja tego promptu. Pomiń ją: z góry
  podpowiada wysoką ocenę, a część jej komend nie może niczego znaleźć.
  Wcześniejsze raporty z przeglądów otwórz dopiero po wystawieniu własnych ocen.

## Praca na kopii

Próby wykonuj na kopii repozytorium w katalogu tymczasowym. W oryginale jedyną
zmianą ma być plik z raportem. Nie otwieraj w nim plików z hasłami i sesjami
(`.env`, `auth.json`, katalogi profili przeglądarki). Aplikacja na portach 5001
i 5002 może należeć do użytkownika, więc własną uruchom na innych portach.
Zatrzymuj tylko te procesy, które sam uruchomiłeś.

```bash
git clone --no-hardlinks <oryginał> <kopia>       # bez plików ignorowanych: haseł, sesji, używanych baz
git -C <oryginał> diff HEAD --binary | git -C <kopia> apply --allow-empty   # niezacommitowane zmiany; nowe pliki dołóż osobno

# dalej w katalogu kopii
cp config/environments.example.json config/environments.json   # zmień port w obu wpisach APP_URL, np. na 5101 i 5102
# utwórz .env (framework sam go wczytuje) z czterema wierszami; hasła są w mock_app/README.md:
#   FW_HEADLESS=true   FW_BROWSER_CHANNEL=chromium   TEST_PASSWORD=...   TEST_ADMIN_PASSWORD=...

python -c "from mock_app.v2 import create_app; create_app().run(port=5102, use_reloader=False)"   # w tle; v1 analogicznie

pytest -m framework                                   # bez przeglądarki i aplikacji
pytest -m destructive --env=shopmock_v2               # szeregowo
pytest -m "not destructive" -n 2 --env=shopmock_v2    # równolegle
```

- Zależności są w `requirements.txt` i `mock_app/requirements.txt`. Instaluj je tylko
  w środowisku wirtualnym wewnątrz kopii. Przeglądarkę pobiera
  `playwright install chromium`; ze zmienną `PLAYWRIGHT_BROWSERS_PATH` ustawioną na
  katalog tymczasowy nie zmieni to niczego na komputerze użytkownika.
- W gotowym środowisku może być zainstalowana inna kopia tego frameworka. Skrypty
  pomocnicze uruchamiaj z `PYTHONPATH` ustawionym na swoją kopię i wypisuj w nich
  `core.__file__`, inaczej możesz badać cudzy kod.
- Pełny zestaw przeglądarkowy jednej wersji trwa od kilku do kilkunastu minut, więc
  uruchamiaj go w tle. Kilka kopii można testować jednocześnie, jeżeli każda ma
  własne porty.
- Limit czasu pojedynczej akcji jest krótki. Awarię, która wygląda na jego
  przekroczenie na obciążonym komputerze, powtórz, zanim ją zgłosisz.
- Zanim napiszesz, że test nie zauważył awarii, upewnij się, że awaria naprawdę
  wystąpiła: aplikacja została uruchomiona ponownie, a zepsute zachowanie widać bez
  testu. Przed następną próbą przywróć czysty kod i świeżą bazę.
- Tropy, komendy i wyniki prób zapisuj na bieżąco w pliku poza oryginałem. Początek
  rozmowy może zniknąć z kontekstu, zanim zaczniesz pisać raport.

## Pięć rodzajów prób

Te próby mówią o tym frameworku najwięcej. Dobór przykładów i ich liczba należą do
Ciebie, ale każdy rodzaj ma się w przeglądzie pojawić. Zapisuj wszystkie, także te,
które niczego nie wykazały: ich lista trafi do raportu.

| Próba | Na jakie pytanie odpowiada |
|---|---|
| Zepsuj aplikację tak, jak zrobiłaby to prawdziwa regresja, i uruchom testy, które powinny to zauważyć | Czy testy naprawdę chronią funkcje? |
| Wprowadź naruszenie, które ma wykryć strażnik, hook albo test jednostkowy, także zapisane inaczej niż w przykładach z dokumentacji | Czy reguły są egzekwowane, czy tylko opisane? |
| Podaj błędną konfigurację, wyłącz aplikację, usuń hasło, pomyl nazwę zmiennej | Czy awaria jest głośna i zrozumiała, czy kończy się na zielono? |
| Doprowadź do awarii testu i ustal przyczynę wyłącznie z raportu, logu i trace’a Playwrighta; przeszukaj te pliki pod kątem haseł | Czy diagnostyka wystarcza i czy nic nie wycieka? |
| Wykonaj dosłownie przepis z dokumentacji: nowa strona, nadpisanie v2, workflow, test | Czy da się z tego korzystać bez autora obok? |

Typowe słabe punkty takich frameworków, do inspiracji, a nie do odhaczania:

- warunek oczekiwania spełniony jeszcze przed akcją,
- natychmiastowy odczyt (`is_visible()`, `count()`) tam, gdzie element dopiero się pojawi,
- utworzenie obiektu następnej strony bez poczekania na nawigację,
- obsługa okna dialogowego podpięta po kliknięciu, które je wywołuje,
- sprzątanie, które się nie wykona albo zasłoni właściwy błąd,
- sekundy podane tam, gdzie Playwright oczekuje milisekund,
- strażnik, który jest zielony, bo niczego nie skanuje,
- test jednostkowy, który sprawdza funkcję pomocniczą albo mocka, a nie to, że mechanizm jest podłączony,
- okna i podpowiedzi przeglądarki widoczne tylko poza trybem headless.

## Co trzeba ocenić

### A. Czy wynikom można wierzyć? (aspekty 1–4, waga podwójna)

**1. Wiarygodność przebiegu.** Czy kod wyjścia i podsumowanie mówią prawdę o tym, co
się stało? (Pojedyncze testy oceniasz w aspektach 2–4).

- Jakimi drogami przebieg może skończyć się kodem 0, choć niczego istotnego nie
  sprawdził? Weź pod uwagę pominięcia, odfiltrowanie, powtórki, pomylone
  środowisko, połknięte wyjątki i przerwany przebieg równoległy.
- Czy wyniki podane w dokumentacji powtarzają się na świeżej bazie i na bazie już
  używanej, z powtórkami i bez nich?
- Co się dzieje, gdy aplikacja zwalnia, pada w trakcie albo strona się zawiesza (na
  przykład w pętli skryptu)? Czy coś ogranicza czas całego testu? Czy widać, że
  zawiodło środowisko, a nie testowana funkcja?

**2. Testy e2e: siła asercji, pokrycie, czytelność.** Które regresje aplikacji te
testy zauważą, a które przepuszczą?

- Zestaw funkcje aplikacji (trasy i szablony obu wersji) z testami: ścieżka
  poprawna, odmowa, wartości graniczne, uprawnienia. Wskaż luki, przez które
  przejdzie prawdopodobna regresja.
- Które testy zostają zielone po zepsuciu funkcji, której dotyczą? Czy przy danych,
  które są w bazie, taki test w ogóle ma szansę paść?
- Czy wartość oczekiwana pochodzi z niezależnego źródła, czy z tego samego odczytu
  co wartość sprawdzana?
- Czy z kodu testu widać, co sprawdza i na jakich danych? Ile kosztuje dopisanie
  podobnego?
- Czy ręczne przypadki w `test-cases/` opisują to, co naprawdę robi aplikacja
  i przypisany im test?

**3. Izolacja i dane testowe.** Czy test da ten sam wynik uruchomiony sam, w innej
kolejności, równolegle i po awarii poprzednika?

- Co zostaje w aplikacji po teście, także przerwanym w połowie? Kto to sprząta i co,
  jeśli sprzątanie zawiedzie?
- Czy test odmowy nie zniszczy wspólnych danych, jeżeli blokada, którą sprawdza,
  nie zadziała?
- Czy znaczniki `destructive` i `parallel_safe` mówią prawdę o każdym teście, który
  coś zmienia?
- Czy `test_data/` i `tests/constants/` zgadzają się z tym, co aplikacja ma w bazie
  i co wyświetla? Co się dzieje, gdy danych w bazie przybywa?
- Czy sposób przygotowania danych (przez interfejs albo inaczej) jest rozsądny pod
  względem czasu i stabilności?

**4. Synchronizacja i stabilność.** Czy testy czekają na właściwą rzecz i tylko
tyle, ile trzeba?

- Po akcji, która coś zmienia lub przenosi na inną stronę: na co czeka page object
  i czy ten warunek mógł być spełniony już przed akcją?
- Które odczyty są natychmiastowe, choć powinny poczekać? Spowolnij aplikację na
  różne sposoby: późna odpowiedź serwera, treść dosyłana po nagłówku strony, zmiana
  bez przeładowania strony. Zobacz, co się sypie, a co przechodzi ze starą wartością.
- Czy framework korzysta z tego, co Playwright daje sam (automatyczne czekanie,
  asercje `expect`), czy to obchodzi, i z jakim skutkiem?
- Czy poziomy limitów czasu (timeoutów) działają tak, jak je opisano, i czy po
  awarii widać, który zadziałał?
- Powtórz wybrany zestaw kilka razy: które testy są niestabilne? Na co idzie czas
  przebiegu?

### B. Czy da się na tym budować? (aspekty 5–8)

**5. Architektura i warstwy.** Czy podział odpowiedzialności jest prawdziwy i czy
pomaga przy zmianach?

- Zbuduj rzeczywisty graf importów i porównaj go z deklarowanym. Gdzie są cykle,
  importy wewnątrz funkcji i zależności odwrotne do deklarowanych?
- Jak zachowuje się mechanizm wersji (`PageFactory`, `@version_page`) przy
  pomyłkach: zapomniany dekorator, zła klasa bazowa, trzecia wersja aplikacji,
  strona istniejąca tylko w jednej wersji?
- Czy `BasePage`, workflow i `tests/conftest.py` mają jasną rolę?
- Ilu plików i jakiej wiedzy wymagają typowe zmiany: nowa strona, nowa wersja
  aplikacji, nowe środowisko?

**6. Page objecty, komponenty i lokatory.** Czy klasę strony da się przeczytać
i bezpiecznie zmienić?

- Czy metody publiczne przyjmują i zwracają wartości z dziedziny, a odczyty nie mają
  skutków ubocznych?
- Czy selektory wskazują dokładnie jeden, właściwy element w szablonach swojej
  wersji? Co się dzieje przy apostrofie, cudzysłowie lub powtórzonej nazwie?
- Czy odczyty liczb, kwot, statusów i list zwracają to, co widać na ekranie, także
  dla pustej listy, jednego elementu i wielu elementów?
- Co zwracają metody logowania, okien dialogowych, kart przeglądarki i pobierania
  plików, gdy oczekiwane zdarzenie nie nastąpi?
- Czy nadpisania v2 zmieniają tylko to, co się różni?

**7. Strażnicy i testy frameworka.** Czy reguły są egzekwowane, czy tylko zapisane?

- Czego pilnuje każdy strażnik w `tests/test_*.py` i gdzie jest ślepy? Najważniejsze
  sprawdź próbą: naruszenie w typowej postaci, w innym naturalnym zapisie i kod
  poprawny, który nie powinien wywołać alarmu.
- Zepsuj mechanizm w `core/`, `infrastructure/`, `config/` lub `tests/conftest.py`,
  także przez samo odłączenie wywołania. Czy któryś test to zauważy?
- Czy hook z `.cursor/` i `scripts/pre-commit-checklist.sh` robią to, co zapowiadają?
- Które ważne reguły nie mają żadnego strażnika? Co wykryłaby analiza statyczna
  (typy, lint)?

**8. Adopcja, CI i przenośność (waga podwójna).** Ile naprawdę kosztuje przeniesienie
na inną aplikację i inny system?

- Przejdź w kopii rozdział „Adopting the framework for your SUT” z `CONTRIBUTING.md`
  i zapisz wszystko, co się zepsuło albo wymagało domysłu.
- Gdzie w części ogólnej zaszyto założenia ShopMock?
- Czy na czystej maszynie wystarczą pliki śledzone przez git i opis CI z README?
  Co z przebiegu w CI blokuje scalenie zmian, a co tylko informuje?
- Zainstaluj zależności od zera w nowym środowisku. Jakie wersje przyszły i czy
  testy frameworka i testy e2e nadal przechodzą?
- Jak to działa na Linuksie, w kontenerze i na innej przeglądarce?

### C. Czy da się z tym pracować na co dzień? (aspekty 9–13)

**9. Konfiguracja i uruchamianie.** Czy błąd konfiguracji wychodzi od razu,
z komunikatem, który mówi, co zrobić?

- Sprawdź kolejność źródeł: wiersz poleceń, zmienne `FW_*`, `.env`, wartości
  domyślne. Czy każda opcja naprawdę coś zmienia, czy któraś jest po cichu
  ignorowana?
- Podaj literówkę, wartość pustą, spoza zakresu, sprzeczną z inną. Co widzi
  użytkownik?
- Trzy mechanizmy logowania dla SSO i certyfikatów oraz `check_session.py`: co z nich
  sprawdzono naprawdę, a co tylko na mockach?
- Czy podział na `smoke`, `regression` i resztę daje szybki i sensowny podzbiór?

**10. Diagnostyka awarii.** Czy ktoś, kto nie pisał testu, znajdzie przyczynę na
podstawie samych plików z przebiegu?

- Doprowadź do kilku różnych awarii: zły selektor, asercja, błąd aplikacji, awaria
  w fixture, nieudane logowanie. Jak daleko od przyczyny pojawia się objaw? Oceń to
  także w trybie równoległym.
- Co z pierwszej próby zostaje po automatycznej powtórce, a co z całego przebiegu po
  następnym uruchomieniu?
- Czy log pokazuje, co się stało, bez zalewania szumem?
- Czy nakładki na Playwrighta (log akcji, `expect`, kroki Allure) nie zmieniają
  zachowania i nie ukrywają właściwego błędu?

**11. Dane wrażliwe.** Czy hasła, sesje i dane klientów mogą wyciec przez artefakty,
logi albo repozytorium?

- Jakimi drogami wartość wpisana w pole trafia do plików, które zostają po udanym
  i po nieudanym teście: konsola, log, Allure, raport HTML, trace, źródło strony?
  Sprawdź to własnym, rozpoznawalnym hasłem, także wtedy, gdy nie powiedzie się samo
  wpisanie.
- Które z tych dróg obejmuje maskowanie i co zmieniają jego ustawienia?
- Czy `.gitignore` obejmuje wszystko, co przebieg potrafi zostawić?

**12. Dokumentacja.** Czy nowa osoba zrobi z nią swoją pracę?

- Gdzie przepisy wykonane dosłownie przestają działać albo łamią inną regułę tego
  samego repozytorium?
- Które twierdzenia są nieprawdziwe albo przeczą sobie w różnych plikach? Co
  pilnuje, żeby opis nie rozjechał się z kodem?
- Ile trzeba przeczytać, żeby dodać jeden test?
- Czy instrukcje dla agentów AI (`.cursor/`) zgadzają się z kodem?

**13. Prostota i koszt utrzymania.** Czy ilość mechanizmów jest proporcjonalna do
tego, co dają?

- Które mechanizmy zarabiają na swój koszt, a które nie? Co nie ma żadnego użycia?
- Gdzie framework sięga do wewnętrznych części pytest, Playwrighta lub wtyczek i co
  się stanie przy ich aktualizacji?
- Ile trzeba rozumieć, żeby bezpiecznie zmienić jedną rzecz w `tests/conftest.py`
  albo `infrastructure/`?

## Skala ocen i ważność problemów

Punktem odniesienia są potrzeby zespołu, który codziennie polega na wynikach tych
testów. Nie jest nim ideał z podręcznika ani przeciętne repozytorium z internetu.

| Ocena | Znaczenie |
|:---:|---|
| 9–10 | Próbowałem to złamać i się nie udało. Zostały najwyżej drobiazgi. |
| 7–8 | Można na tym polegać. Są konkretne braki do naprawienia, ale żaden nie daje fałszywego wyniku. |
| 5–6 | Działa w typowym użyciu, ale zespół trafi na sytuację, w której to zawiedzie albo wprowadzi go w błąd. |
| 3–4 | Istotna część nie robi tego, co obiecuje. Przed użyciem trzeba ją przerobić. |
| 1–2 | Szkodzi albo nie działa. |
| — | Nie zbadano. Napisz dlaczego. |

| Ważność | Kryterium |
|---|---|
| **Krytyczny** | W typowym użyciu framework daje fałszywy wynik (zielony przy zepsutej funkcji albo czerwony przy sprawnej), ujawnia prawdziwe hasło lub niszczy dane. |
| **Wysoki** | To samo w sytuacji rzadszej, ale realnej. Albo mechanizm ochronny zawodzi tam, gdzie zespół będzie na nim polegał. Albo bez poprawki nie da się przenieść frameworka na inną aplikację. |
| **Średni** | Wprowadza w błąd lub kosztuje czas: myląca diagnostyka, nieprawdziwa dokumentacja, kruche rozwiązanie, luka w strażniku dla mniej typowego zapisu, zbędna złożoność. |
| **Niski** | Lokalna niespójność bez wpływu na wynik i bez istotnego kosztu. |

Rozróżniaj dwie sytuacje. Test, który dotyczy funkcji i nie zauważa jej awarii, daje
fałszywie zielony wynik. Funkcja bez żadnego testu to luka w pokryciu: jej ważność
zależy od tego, co się stanie, gdy funkcja się zepsuje. Uprawnienia i pieniądze
znaczą więcej niż wygląd.

Hasło, które w typowym użyciu samo trafia poza komputer (konsola CI, publikowany
raport), to problem krytyczny. Jeżeli dzieje się to tylko w rzadszej sytuacji albo hasło
zostaje w pliku lokalnym, który ktoś musi dopiero przekazać, problem jest wysoki.

Oceny i lista problemów muszą do siebie pasować:

- oceny są całkowite; problem krytyczny ogranicza ocenę aspektu do 4, wysoki do 6,
  średni do 8,
- ocena 9–10 wymaga próby złamania i co najmniej średniej pewności,
- przypuszczenia nie obniżają oceny, tylko pewność,
- problem liczy się w jednym aspekcie, tym, którego dotyczy najbardziej.

Ocena ogólna i średnie grup A, B, C to średnie ważone z jednym miejscem po przecinku:
aspekty 1–4 i 8 liczą się podwójnie, aspekty bez oceny pomijasz. Policz je narzędziem.
Jeżeli Twoje ogólne wrażenie jest inne niż średnia, napisz to i wyjaśnij, zamiast
dopasowywać oceny.

## Raport

Zapisz go w katalogu głównym repozytorium jako `framework_review_RRRR-MM-DD.md`.
W nagłówku podaj oceniany commit, zakres i wykonawcę. Czytelnik może nie znać tej
instrukcji, więc skalę ocen, ważność i nakład objaśnij krótko przy tabelach. Zachowaj
ten układ, żeby kolejne przeglądy dało się porównać:

1. **Werdykt.** Czy na tym budować i pod jakim warunkiem, co jest najmocniejsze, co
   najgroźniejsze. Pierwsze kroki opisz słowami, a nie samymi numerami problemów: ten
   rozdział ma wystarczyć do decyzji. Ocena ogólna i średnie grup A, B, C.
2. **Tabela ocen.** Wszystkie 13 aspektów:

   | # | Aspekt | Waga | Ocena | Pewność | Na czym opieram ocenę | Co dzieli od oceny wyżej |
   |---|---|:---:|:---:|:---:|---|---|

   „Pewność” (wysoka, średnia, niska) mówi, jak głęboko zbadano aspekt. „Na czym
   opieram ocenę” wskazuje próbę lub numer problemu, a nie ogólnik.
3. **Problemy.** Najpierw tabela wszystkich, od najpoważniejszych:

   | ID | Ważność | Aspekt | Miejsce | Skutek | Skąd wiadomo | Nakład |
   |---|---|:---:|---|---|---|:---:|

   „Skąd wiadomo” to: uruchomione, prześledzone albo przypuszczenie. „Nakład” to
   S (do godziny), M (do dnia) albo L (więcej). Pod tabelą opisz problemy krytyczne
   i wysokie według wzoru poniżej. Średnie opisz krócej, ale w tym samym układzie (co
   się dzieje, skąd wiadomo, poprawka). Niskim wystarczy wiersz w tabeli. Poprawkę,
   którą polecasz jako pierwszą, wypróbuj na kopii albo zaznacz, że nie była sprawdzona.
4. **Kwestionowane decyzje.** Mają ID i ważność i stoją w tej samej tabeli co reszta.
   Tutaj dodaj uzasadnienie z dokumentacji i sytuację, w której ono nie wystarcza.
5. **Co działa dobrze.** Rozwiązania, których nie należy ruszać, z dowodem, że
   działają.
6. **Plan działania.** Co zrobić najpierw, co potem, co można zostawić. Przy każdej
   pozycji ID problemów, nakład i próba, która potwierdzi naprawę.
7. **Próby i zakres.** Tabela wszystkich prób: co zmieniono, w której wersji, co
   uruchomiono, czy zostało wykryte. Podsumuj osobno zepsucia aplikacji i naruszenia
   reguł („wykryto X z Y”). Dalej: oceniany commit, uruchomione zestawy i ich wyniki,
   rzeczy niesprawdzone i powód. Jeżeli przegląd obejmował porównanie z wcześniejszym
   raportem: co naprawiono, co zostało, co jest nowe.

W odpowiedzi na czacie podaj werdykt, tabelę ocen, najważniejsze problemy i ścieżkę
do pliku.

Wzór opisu problemu (treść i plik zmyślone, chodzi tylko o formę):

> **P-07 · wysoki · aspekt 10** · `tools/example_export.py`, funkcja `export_results`
>
> **Co się dzieje.** Eksport wyników do arkusza pomija testy, których nazwa ma ponad
> 120 znaków. Zespół widzi w arkuszu mniej awarii, niż było w przebiegu.
>
> **Skąd wiadomo (uruchomione).** Dodałem w kopii nieudany test z nazwą długości 130
> znaków. Raport HTML go pokazuje, arkusz nie: 12 wierszy zamiast 13.
>
> **Poprawka.** Skracać nazwę przy zapisie zamiast pomijać wiersz. Nakład S. Naprawę
> potwierdzi powtórzenie tej samej próby: 13 wierszy.

## Kiedy przegląd jest skończony

- Każdy aspekt ma ocenę opartą na próbie lub prześledzonym kodzie albo kreskę
  z wyjaśnieniem. Przy zawężonym przeglądzie kreskę dostaje wszystko spoza zakresu.
- Uruchomiono do końca testy frameworka i testy przeglądarkowe obu wersji, a każdy
  test nieudany, powtórzony lub pominięty jest wyjaśniony.
- Wystąpił każdy z pięciu rodzajów prób.
- Problemy krytyczne i wysokie, także te zgłoszone przez subagentów, potwierdziłeś
  uruchomieniem albo napisałeś, dlaczego się nie dało.
- Raport jest zapisany, uruchomione przez Ciebie procesy zatrzymane, a `git status`
  w oryginale różni się od stanu sprzed przeglądu tylko o plik raportu.
