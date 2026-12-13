# Glitre Nett

Henter nettleie fra Glitre Nett inn i Home Assistant.

Du får to sensorer per målepunkt:

- **Energiledd** — prisen for timen du er inne i, i kr/kWh inkl. mva. Timeprisene som er hentet ligger på attributtet `prices`.
- **Kapasitetsledd** — månedsprisen for trinnet API-et sier målepunktet ligger på. Hele trappen ligger på attributtet `steps`.

Glitre oppgir ikke alltid hvilket trinn du ligger på. Da står kapasitetsleddet som ukjent, mens trappen likevel ligger i attributtet.

Prisene er ment for styring hjemme. De kan avvike litt fra fakturaen.

## Det du trenger

1. En API-nøkkel fra Glitre Nett. Den bestilles på siden deres for API for nettleiepriser.
2. Målepunkt-ID fra fakturaen. 16–18 siffer, ofte 18.

## Installere

[![Åpne repoet i HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=pissten&repository=glitre&category=integration)

I HACS: søk etter **Glitre Nett**, last ned, og start Home Assistant på nytt.

Du kan også kopiere mappen `custom_components/glitre` til `config/custom_components/glitre` og starte på nytt.

Gå deretter til **Innstillinger → Enheter og tjenester → Legg til integrasjon**, og søk etter **Glitre Nett**.

Nøkkelen sjekkes med en gang. Feil nøkkel eller ukjent målepunkt blir avvist før noe lagres. Nøkkelen blir liggende i Home Assistant, ikke i dette repoet.

## Oppdatering

API-et spørres omtrent hver sjette time. Sensoren for energiledd bytter likevel timepris når klokken slår, uten et nytt kall. Morgendagens priser tas med når Glitre har publisert dem.
