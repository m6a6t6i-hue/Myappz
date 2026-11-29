# Myappz

Strona Mytify i Myhrome: https://m6a6t6i-hue.github.io/Myappz/

- `index.html`: cała strona (PL i EN), style i skrypt w jednym pliku.
- `img/`: zrzuty ekranu i ikony. Podmiana: wrzuć plik o tej samej nazwie.
- `.github/workflows/pages.yml`: publikacja strony po każdej zmianie.
- `.github/workflows/pliki.yml`: co 15 minut (harmonogram GitHub Actions może mieć opóźnienie) kopiuje najnowsze APK i instalatory obu aplikacji do wydania tego repozytorium pod stałymi nazwami (Mytify.apk, Mytify-Setup.exe, Myhrome.apk, Myhrome-Setup.exe).

Strona publikuje `versions.json` z tagiem konkretnego wydania. Myhrome dodatkowo sprawdza aktualne, kompletne wydanie bezpośrednio przez API GitHuba; kopia Myappz jest zapasowa.
