# Myappz

Strona Mytify i Myhrome: https://m6a6t6i-hue.github.io/Myappz/

- `index.html`: cała strona (PL i EN), style i skrypt w jednym pliku.
- `img/`: zrzuty ekranu i ikony. Podmiana: wrzuć plik o tej samej nazwie.
- `.github/workflows/pages.yml`: publikacja strony po każdej zmianie.
- `.github/workflows/pliki.yml`: co 15 minut (harmonogram GitHub Actions może mieć opóźnienie) kopiuje najnowsze APK i instalatory obu aplikacji do wydania tego repozytorium pod stałymi nazwami (Mytify.apk, Mytify-Setup.exe, Myhrome.apk, Myhrome-Setup.exe).

Strona publikuje `versions.json` z tagiem konkretnego wydania. Myhrome dodatkowo sprawdza aktualne, kompletne wydanie bezpośrednio przez API GitHuba; kopia Myappz jest zapasowa.

- `.github/workflows/apki.yml`: co 15 minut kopiuje najnowsze testowe APK Myightroom i Myideo z prywatnych wydań myappz-builds do publicznych wydań Myappz i zapisuje `apk-downloads.json`. Wymaga sekretu `MYAPPZ_BUILDS_READ_TOKEN` (fine-grained, Contents: read na myappz-builds).

## Bug reports

The public report form uses FormSubmit.co's standard multipart POST, with separate screenshot fields and its default CAPTCHA. It sends reports to mateusz@kanik.dev. Before accepting real reports, submit a text-only test from the deployed site, confirm the activation email, then send a separate test containing screenshots and verify receipt. Attachments submitted before activation may be lost. Once activated, replace the email endpoint with the opaque form ID supplied by FormSubmit if desired. The browser validates up to five PNG/JPG/WebP images totalling 10 MB; the provider enforces its own server limits. No SMTP credentials are stored in the repository. The thanks page confirms submission for processing, not mailbox delivery.
