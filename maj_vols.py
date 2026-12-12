# Maroc Évasion — met à jour les données de vol avec l'API Aviasales
# (Travelpayouts Data API) et écrit, à la racine de ce dossier :
#   - bons-plans.json : section « Bons plans et alertes prix » de l'accueil
#   - vols-prix.json  : prix de vol réels utilisés par le calculateur de budget
#
# Le site lit ces deux fichiers depuis raw.githubusercontent.com : aucun
# redéploiement Netlify n'est nécessaire.
#
# Le jeton API n'est JAMAIS écrit dans le code : il est lu dans la variable
# d'environnement AVIASALES_TOKEN (secret GitHub Actions du même nom).
#
#   $env:AVIASALES_TOKEN = "..."
#   python maj_vols.py
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent
API = 'https://api.travelpayouts.com/aviasales/v3/prices_for_dates'
MARKER = '359765'
NB_MOIS = 4
NB_BONS_PLANS = 6
BAISSE_MIN = 0.15

# Aéroports de départ : mêmes id que aeroportsDepart dans donnees/simulateur-prix.js du site
DEPARTS = {
    'paris': ('PAR', 'Paris'),
    'marseille': ('MRS', 'Marseille'),
    'lyon': ('LYS', 'Lyon'),
    'nantes': ('NTE', 'Nantes'),
    'lille': ('LIL', 'Lille'),
    'bruxelles': ('BRU', 'Bruxelles'),
    'geneve': ('GVA', 'Genève'),
    'montreal': ('YMQ', 'Montréal'),
}

ARRIVEES = {
    'RAK': 'Marrakech', 'FEZ': 'Fès', 'RBA': 'Rabat', 'TNG': 'Tanger',
    'OZZ': 'Ouarzazate', 'AGA': 'Agadir', 'ESU': 'Essaouira', 'VIL': 'Dakhla',
    'ERH': 'Errachidia',
}

# Villes du calculateur : aéroports marocains utilisables, le moins cher l'emporte
VILLES = {
    'marrakech': ['RAK'], 'fes': ['FEZ'], 'rabat': ['RBA'], 'tanger': ['TNG'],
    'chefchaouen': ['TNG', 'FEZ'], 'ait-ben-haddou': ['OZZ', 'RAK'],
    'ifrane': ['FEZ'], 'toubkal-imlil-ourika': ['RAK'], 'agadir': ['AGA'],
    'taghazout': ['AGA'], 'essaouira': ['ESU', 'RAK'], 'dakhla': ['VIL'],
    'marzouga': ['ERH', 'OZZ', 'FEZ'], 'ouarzazate': ['OZZ', 'RAK'],
}

MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
        'septembre', 'octobre', 'novembre', 'décembre']


def appel(params):
    params = dict(params, currency='eur', one_way='false', sorting='price', limit=1)
    url = API + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'X-Access-Token': os.environ["AVIASALES_TOKEN"]})
    for essai in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                rep = json.loads(r.read().decode('utf-8'))
            return (rep.get('data') or [None])[0]
        except urllib.error.HTTPError as e:
            if e.code == 429 and essai < 3:
                time.sleep(5 * (essai + 1))
                continue
            if e.code in (400, 404):
                return None
            sys.exit('Erreur HTTP %s : %s\nJSON existants conservés.'
                     % (e.code, e.read().decode('utf-8', 'replace')))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            if essai < 3:
                time.sleep(5 * (essai + 1))
                continue
            sys.exit('API Aviasales injoignable ou réponse invalide : %s\nJSON existants conservés.' % e)


def mois_a_venir():
    d = date.today().replace(day=1)
    for _ in range(NB_MOIS):
        yield d.strftime('%Y-%m')
        d = (d + timedelta(days=32)).replace(day=1)


def date_fr(iso):
    d = datetime.fromisoformat(iso).date()
    return '%d %s' % (d.day, MOIS[d.month - 1])


def bon_plan(dep_id, arr, offres):
    meilleure = min(offres, key=lambda o: o['price'])
    habituel = round(statistics.median(o['price'] for o in offres))
    aller, retour = meilleure.get('transfers', 0), meilleure.get('return_transfers', 0)
    if aller == 0 and retour == 0:
        vol = 'vols directs'
    else:
        vol = 'escales : %d à l’aller, %d au retour' % (aller, retour)
    details = 'Aller-retour %s → %s, %s → %s, %s' % (
        meilleure.get('origin_airport', ''), meilleure.get('destination_airport', arr),
        date_fr(meilleure['departure_at']),
        date_fr(meilleure['return_at']) if meilleure.get('return_at') else '?', vol)
    return {
        'type': 'vol',
        'titre': '%s → %s' % (DEPARTS[dep_id][1], ARRIVEES[arr]),
        'details': details,
        'prix': meilleure['price'],
        'ancien_prix': habituel if habituel > meilleure['price'] else None,
        'devise': '€',
        'constate': date.today().strftime('%d/%m/%Y'),
        'expire': (datetime.fromisoformat(meilleure['departure_at']).date() - timedelta(days=1)).isoformat(),
        'lien': 'https://www.aviasales.com' + meilleure['link'] + '&marker=' + MARKER,
        '_baisse': 1 - meilleure['price'] / habituel if habituel else 0,
    }


def ecrire_json(chemin, donnees):
    # écriture dans un fichier temporaire puis remplacement : un fichier n'est
    # jamais laissé à moitié écrit
    tmp = chemin.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, chemin)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if not os.environ.get('AVIASALES_TOKEN'):
        sys.exit('Définissez la variable d’environnement AVIASALES_TOKEN.')

    mois = list(mois_a_venir())
    # meilleur aller-retour par mois, pour chaque route
    routes = {}
    for dep_id, (code, nom) in DEPARTS.items():
        for arr in ARRIVEES:
            offres = []
            for m in mois:
                o = appel({'origin': code, 'destination': arr, 'departure_at': m})
                if o and o.get('price'):
                    offres.append(o)
                time.sleep(0.1)
            routes[(dep_id, arr)] = offres
            print('%s → %s : %s' % (nom, ARRIVEES[arr], [o['price'] for o in offres]))

    # Aucun prix reçu : on s'arrête sans toucher aux JSON de la veille
    if not any(routes.values()):
        sys.exit('L’API n’a renvoyé aucun prix. JSON existants conservés.')

    # Calculateur : prix habituel (médiane des meilleurs prix mensuels), aéroport le moins cher
    prix = {}
    for dep_id in DEPARTS:
        prix[dep_id] = {}
        for ville, aeroports in VILLES.items():
            medianes = [statistics.median(o['price'] for o in routes[(dep_id, a)])
                        for a in aeroports if routes[(dep_id, a)]]
            if medianes:
                prix[dep_id][ville] = round(min(medianes))
    if not any(prix.values()):
        sys.exit('Aucun prix exploitable pour le calculateur. JSON existants conservés.')

    # Bons plans : les plus fortes baisses par rapport au prix habituel, 2 max par départ
    candidats = [bon_plan(d, a, o) for (d, a), o in routes.items() if len(o) >= 3]
    candidats.sort(key=lambda b: -b['_baisse'])
    choisis, par_depart = [], {}
    for b in candidats:
        dep = b['titre'].split(' → ')[0]
        if b['_baisse'] >= BAISSE_MIN and par_depart.get(dep, 0) < 2:
            choisis.append(b)
            par_depart[dep] = par_depart.get(dep, 0) + 1
        if len(choisis) == NB_BONS_PLANS:
            break
    for b in choisis:
        del b['_baisse']
        if b['ancien_prix'] is None:
            del b['ancien_prix']

    maj = date.today().strftime('%d/%m/%Y')
    # Même contenu que window.BONS_PLANS (donnees/bons-plans.js du site)
    ecrire_json(RACINE / 'bons-plans.json', {'maj': maj, 'offres': choisis})
    # Même contenu que window.VOLS_PRIX (donnees/vols-prix.js du site)
    ecrire_json(RACINE / 'vols-prix.json', {'maj': maj, 'prix': prix})

    print('%d bons plans, prix de vol pour %d départs. Mise à jour : %s' % (len(choisis), len(prix), maj))


if __name__ == '__main__':
    main()
