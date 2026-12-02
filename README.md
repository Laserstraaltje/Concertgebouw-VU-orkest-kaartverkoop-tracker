# VU-Orkest tickettracker

Een statisch dashboard voor de kaartverkoop van het VU-Orkest in de Grote Zaal van Het Concertgebouw. De tracker leest de openbare Tixly-zaalplattegrond en bewaart periodieke meetpunten in `site/data/vu_orkest_tickets.csv`.

## Telling

- De podiumplaatsen bovenaan de zaalplattegrond (prijszone 4, kaartpositie boven `y=600`) zijn uitgesloten, ook zolang ze nog niet beschikbaar zijn.
- Circa 150 gereserveerde plaatsen worden afgetrokken van de verkoopbare capaciteit.
- `Geschat verkocht` is de resterende capaciteit min het aantal op dat moment selecteerbare stoelen. Dit is een schatting; een tijdelijke blokkade of reservering kan als verkocht lijken.
- De podiumuitsluiting volgt de positie en prijszone in de gepubliceerde SVG. Controleer die selectie als de zaalplattegrond verandert.
- `site/leiden.html` toont daarnaast de kaartverkoop voor de Stadsgehoorzaal. De eerste momentopname telt 834 stoelen op de plattegrond en gebruikt de voorlopige schatting van 0–20 verkochte tickets. Omdat de openbare Ticketmatic-plattegrond niet laat zien of niet-selecteerbare stoelen verkocht, gereserveerd of nog niet geopend zijn, worden die niet als verkochte tickets geteld. Deze momentopname wordt handmatig bijgewerkt.

## Lokaal draaien

Vereist Python 3.11 of nieuwer voor `zoneinfo`.

```powershell
python -m unittest discover -s tests
python scripts/update_tracker.py
python -m http.server 8000 --directory site
```

Open daarna `http://localhost:8000`. De dashboardpagina leest meetgegevens via `fetch`, dus gebruik een lokale webserver in plaats van het HTML-bestand rechtstreeks te openen.

## Publiceren

De GitHub Actions-workflow meet ongeveer iedere zes uur, voegt de meting toe aan de CSV en publiceert de statische site met GitHub Pages. Zet in de repository-instellingen onder **Pages** de publicatiemethode op **GitHub Actions**. Je kunt de workflow ook handmatig starten.
