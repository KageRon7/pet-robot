"""
Sahte olay üretecinin testleri.

Repo kök klasöründen çalıştır:
    python -m unittest tools.fake_events.test_uretec -v
"""

import asyncio
import json
import unittest

from contracts import OBJECT_EVENTS, BrainContext, Decision, EventType, FaceTrack, PerceptionEvent
from .kullanici import KullaniciAyarlari
from .uretec import SahteOlayUreteci

# Sözleşme 0.2 (8 Aralık) ile gelen 19 olay
YENI_OLAYLAR = {
    "hand_near", "face_covered", "face_uncovered", "head_down_long", "answer_yes", "answer_no",
    "room_dark", "room_bright", "second_face_appeared", "second_face_gone", "hand_wave", "thumbs_up",
    "middle_finger", "stop", "shush", "salute", "object_appeared", "object_gone", "object_shown",
}
# Her zaman bu sırayla gelmesi gereken çiftler: (başlangıç, bitiş)
CIFTLER = [("face_covered", "face_uncovered"), ("room_dark", "room_bright"),
           ("second_face_appeared", "second_face_gone")]

MODELLER = {"A1": FaceTrack, "A2": PerceptionEvent, "B1": BrainContext, "B2": Decision}


# Verilen tohumla on dakikalık bir oturumu beklemeden üretir ve listeye toplar.
def oturum_uret(tohum: int, sure_s: float = 600, kanallar=("A1", "A2", "B1", "B2"), ayarlar=None) -> list:
    async def topla():
        uretec = SahteOlayUreteci(tohum=tohum, hiz=0, kanallar=kanallar, baslangic_zamani=1_791_800_000.0,
                                  kullanici_ayarlari=ayarlar)
        return [m async for m in uretec.akis(sure_s)]

    return asyncio.run(topla())


class UretecTestleri(unittest.TestCase):
    # Her mesajın JSON hali, sözleşme modeline geri okunabilmeli (format bozulmamalı).
    def test_her_mesaj_sozlesmeye_uyar(self):
        for tohum in range(5):
            for mesaj in oturum_uret(tohum):
                MODELLER[mesaj.kanal].model_validate_json(mesaj.json())

    # Aynı tohum her seferinde birebir aynı akışı vermeli; hata tekrar üretilebilsin diye.
    def test_ayni_tohum_ayni_akis(self):
        birinci = [m.json() for m in oturum_uret(7, 120)]
        ikinci = [m.json() for m in oturum_uret(7, 120)]
        self.assertEqual(birinci, ikinci)

    # Her A2 olayının ardından bir B1 gelmeli; B2 sayısı da olay sayısına eşit olmalı.
    def test_her_olaya_baglam_ve_karar(self):
        mesajlar = oturum_uret(3, kanallar=("A2", "B1", "B2"))
        kanallar = [m.kanal for m in mesajlar]
        for i, kanal in enumerate(kanallar):
            if kanal == "A2":
                self.assertEqual(kanallar[i + 1], "B1")
        # Oturumun son anındaki kararlar bekleyen listede kalabilir.
        self.assertLessEqual(kanallar.count("A2") - kanallar.count("B2"), 1)
        self.assertGreater(kanallar.count("A2"), 10)

    # user_arrived ve user_left sırayla gelmeli; gelmeden gitmek olmaz.
    def test_gelis_gidis_sirasi(self):
        for tohum in range(5):
            gelis_gidis = [m.veri.event for m in oturum_uret(tohum, kanallar=("A2",))
                           if m.veri.event in ("user_arrived", "user_left")]
            self.assertEqual(gelis_gidis[0], "user_arrived")
            for onceki, sonraki in zip(gelis_gidis, gelis_gidis[1:]):
                self.assertNotEqual(onceki, sonraki)

    # A1 saniyede ~15 mesaj olmalı; yüz yokken konum null olmalı.
    def test_yuz_takibi(self):
        a1 = oturum_uret(1, sure_s=60, kanallar=("A1",))
        self.assertAlmostEqual(len(a1), 900, delta=2)
        for mesaj in a1:
            veri = json.loads(mesaj.json())
            if not veri["present"]:
                self.assertIsNone(veri["x"])

    # Kanal filtresi verildiğinde sadece o kanalın mesajları gelmeli.
    def test_kanal_filtresi(self):
        self.assertEqual({m.kanal for m in oturum_uret(2, kanallar=("B2",))}, {"B2"})

    # kuyruga_aktar, router testleri için mesajları asyncio.Queue'ya koymalı.
    def test_kuyruga_aktar(self):
        async def calistir():
            kuyruk: asyncio.Queue = asyncio.Queue()
            await SahteOlayUreteci(tohum=1, hiz=0, kanallar=("A1",)).kuyruga_aktar(kuyruk, sure_s=1)
            return kuyruk.qsize()

        self.assertEqual(asyncio.run(calistir()), 15)


    # Yeni 19 olayın hepsi üretilmeli (orta parmak nadir olduğu için sıklığı artırılmış ayarla).
    def test_yeni_olaylarin_hepsi_uretilir(self):
        ayarlar = KullaniciAyarlari(orta_parmak_dakikada=1.0, el_isareti_dakikada=4.0)
        gorulen = set()
        for tohum in range(6):
            gorulen |= {m.veri.event.value for m in oturum_uret(tohum, kanallar=("A2",), ayarlar=ayarlar)}
        self.assertEqual(YENI_OLAYLAR - gorulen, set())
        self.assertTrue(YENI_OLAYLAR <= {e.value for e in EventType})

    # Çift olaylar sırayla gelmeli: kapatmadan açma, kararmadan aydınlanma olmaz.
    def test_cift_olaylar_sirali(self):
        for tohum in range(5):
            olaylar = [m.veri.event.value for m in oturum_uret(tohum, kanallar=("A2",))]
            for bas, son in CIFTLER:
                sira = [o for o in olaylar if o in (bas, son)]
                for i, o in enumerate(sira):
                    self.assertEqual(o, bas if i % 2 == 0 else son, (tohum, bas, sira))

    # Eşya olaylarında label dolu, diğerlerinde boş; object_gone hep masadaki bir eşya için gelir.
    def test_esya_label_ve_gelme_gitme(self):
        for tohum in range(5):
            masada = set()
            for m in oturum_uret(tohum, kanallar=("A2",)):
                olay = m.veri
                self.assertEqual(olay.label is not None, olay.event in OBJECT_EVENTS)
                if olay.event == "object_appeared":
                    self.assertNotIn(olay.label, masada)
                    masada.add(olay.label)
                elif olay.event == "object_gone":
                    self.assertIn(olay.label, masada)
                    masada.remove(olay.label)

    # B1 eşya adını (label) beyne taşımalı.
    def test_b1_label_tasir(self):
        b1ler = [m.veri for m in oturum_uret(1, kanallar=("B1",))]
        etiketli = [o for b in b1ler for o in b.recent_events if o.event in OBJECT_EVENTS]
        self.assertTrue(etiketli)
        self.assertTrue(all(o.label is not None for o in etiketli))

    # yeni_olaylar=False: sadece eski 0.1 olayları (eski testler ve demolar için).
    def test_yeni_olaylar_kapatilabilir(self):
        ayarlar = KullaniciAyarlari(yeni_olaylar=False)
        olaylar = {m.veri.event.value for m in oturum_uret(1, kanallar=("A2",), ayarlar=ayarlar)}
        self.assertEqual(olaylar & YENI_OLAYLAR, set())


if __name__ == "__main__":
    unittest.main()