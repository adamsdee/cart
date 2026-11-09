"""Geographical delivery lanes, independent of same-day/standard price groups."""
import re


# Existing Lagos delivery-area codes. These are operational Island/Lekki and
# Mainland lanes, not the dual_option/extreme_only pricing groups.
LAGOS_ISLAND_AREAS = frozenset('''
    abijo abraham_adesanya agungi ajah awoyaya bogije chevron eleko epe eputu
    eti_osa idado ikate ikota ikoyi ilasan lagos_island lakowe lekki
    lekki_phase_1 lekki_phase_2 ibeju_lekki maroko obalende oniru osapa_london
    sangotedo vgc victoria_island
'''.split())
LAGOS_MAINLAND_AREAS = frozenset('''
    abule_ado abule_egba agbado_oke_odo agboyi_ketu agege ajangbadi ajao_estate
    ajegunle ajeromi_ifelodun alagbado alakuko alapere alimosho amuwo_odofin
    anthony_village apapa aspamda ayobo ayobo_ipaja badagry bariga coker_aguda
    command costain ebute_metta egan egbe_idimu egbeda ejigbo fadeyi fagba
    festac_town gbagada iba idimu ifako_ijaye igando igbo_elerin ijaiye ijanikin
    iju_ishaga ikeja ikorodu ikotun ilasamaja ilupeju ipaja isheri_osun isolo
    itire_ikate iwaya iyana_era iyana_ipaja iyana_oba jibowu ketu kosofe
    lagos_mainland lasu magodo maryland meiran mile_2 mowo mushin obawole ogba
    ogudu ojo ojodu ojodu_berger ojokoro ojota okokomaiko okota olowoora omole
    onipanu oregun oshodi_isolo oworonshoki palmgrove satellite_town seme
    shomolu somolu surulere trade_fair yaba
'''.split())


def delivery_coverage_code(*, delivery_area_code: str | None, state_code: str | None,
                           zone_group_code: str | None) -> str | None:
    if not delivery_area_code:
        return None
    state = str(state_code or '').strip().upper().removeprefix('NG-')
    group = str(zone_group_code or '').strip().lower()
    if group == 'international':
        return group
    if state in {'LA', 'LAGOS'}:
        if group in {'lagos_mainland', 'lagos_island'}:
            return group
        area = re.sub(r'[^a-z0-9]+', '_', delivery_area_code.lower()).strip('_')
        if area in LAGOS_ISLAND_AREAS:
            return 'lagos_island'
        if area in LAGOS_MAINLAND_AREAS:
            return 'lagos_mainland'
        # An unknown Lagos neighbourhood needs mapping, never an invented lane.
        return None
    if state:
        return 'interstate'
    return group if group in {'lagos_mainland', 'lagos_island', 'interstate'} else None
