# brain/ · Kedinin aklı

**Sorumlu:** Azat

Kedinin hangi duyguyu yaşayacağına karar veren kısım. Girdisi Sözleşme B1 (bağlam), çıktısı Sözleşme B2 (karar) formatındadır.

**Nasıl çalışıyoruz:** Bütün geliştirme **sahte beyin** üzerinde yapılır. Sahte beyin, gerçek yapay zekâyla aynı formatta hazır cevaplar döndüren bir sınıftır; böylece API anahtarı olmadan bütün kodu, prompt'u ve cevap kontrolünü yazıp test edebilirsin. Gerçek Claude API, Faz 3'te entegrasyon bilgisayarında bağlanır ve senin kodun hiç değişmez: sadece sahte sınıf yerine gerçek sınıf seçilir. Profesyonel ekipler de dış servislere bağlı kodu böyle geliştirir.

**Başlangıç (Faz 0):** B2 formatında rastgele ama geçerli bir duygu döndüren `SahteBeyin` sınıfı. Ardından kurallı beyin: `smile → happy`, `yawn → sleepy`, `user_left → sad`.

**Kural:** Beyin bozuk veya liste dışı bir cevap üretirse sistem `idle` duygusuna düşer; asla çökmez.


## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `kurallar.py` | Kurallı beyin. `decide(b1)` fonksiyonu B1 alır, `Decision` döner. |
| `tests/fake_brain.py` | Faz 0 sahte beyni. Girdiye bakmadan rastgele bir duygu seçer. |
| `claude_beyin.py` | Claude beyni (Ferhat). Bağlamı Claude'a sorar; cevap bozuk, geç ya da hatalıysa kural beynine döner. |
| `tests/test_claude_beyin.py` | Claude beyninin testleri. Sahte Claude ile çalışır, anahtar gerekmez. |
| `hafiza.py` | Hafıza kapısı: kedinin defterini `yukle()` ile açar, `kaydet()` ile yazar. Şimdilik bellek (`BellekKapi`) ya da JSON dosyası (`JsonKapi`); SQLite gelince sadece kapının arkası değişir. |
| `bag.py` | Bağ (EXP) ve seviye hesabı. EXP = şiddet × yön; aynı iyi olay dakikada bir; kötü olay EXP düşürmez. |
| `istekler.py` | Kedinin istekleri: Hub'daki ihtiyaç düşünce (mama, su, oyun...) klip adıyla istek kararı. |
| `uyku_karakteri.py` | Kedinin uykuculuğu: kullanıcının ilgisiyle şekillenir, şekerleme sürelerini belirler. |
| `tests/test_hafiza.py`, `tests/test_bag.py`, `tests/test_sekerleme.py` | Hafıza kapısı, EXP ve şekerleme testleri. |

## Şekerleme

Kullanıcı masadayken kedi arada kendiliğinden uyur. Uyanık geçen süre rastgele bir eşiği (30–60 dk) geçince şekerleme başlar. Uyku süresi uyanık sürenin yarısı kadar, en az 10 dk, en çok 40 dk; böylece kullanıcının bilgisayarda geçirdiği vaktin yaklaşık üçte biri uykuda geçer. Klip `derin_uyku`, uyanış `yavas_uyanma`.

- İlk 10 dk hiçbir olay kediyi uyandırmaz. Sonrasında bir olay uyandırabilir; süre dolunca kendiliğinden yavaşça uyanır.
- Uyuyan kedi EXP kazanmaz; onu uyandıran olay da EXP getirmez.
- Şekerlemedeki kedi ilgi istemek için uyanmaz. Kullanıcı masada değilken sayaç işlemez.
- Ayarlar `ayarlar.py` içinde `sekerleme_*` alanlarında; `sekerleme_acik=False` ile kapatılır.

### Uyku karakteri

Zar yok, kullanıcı seçmiyor: her kedi "dengeli" (uykuculuk 0.5) başlar ve kullanıcının ilgisiyle şekillenir. Kedi uyanıkken tepki verdiği her iyi olay (gülümseme, el sallama...) bir ilgi sayılır. Her şekerlemenin başında son uyanık döneme bakılır: saatte 6'dan fazla ilgi gördüyse uykuculuk biraz düşer, azsa biraz artar (her seferinde en fazla 0.03). Uykuculuk deftere yazılır, kapanıp açılınca hatırlanır.

| Uykuculuk | Uyku (toplam vaktin) | Uyanık kalma | Şekerleme |
|---|---|---|---|
| 0, hareketli | ~%20 | 45–90 dk | 5–20 dk |
| 0.5, dengeli | ~%33 | 30–60 dk | 10–40 dk |
| 1, uykucu | ~%45 | 20–40 dk | 15–60 dk |

Karar değiştiyse sebep satırına yazılır: `Şekerleme: yaklaşık 25 dk uyuyacak (hafızadan: az ilgi gördü, uykucu oluyor)`. Bağ sayfası `bag_durumu()["uyku_karakteri"]` ile sayıyı değil "hareketli / dengeli / uykucu" adını gösterir.

## Hafıza ve bağ (EXP)

Kedi her iyi olaya verdiği tepkiden EXP kazanır: `EXP = şiddet × yön`. Şiddet beynin tepkiye verdiği güç (puan × alışma × keyif), yön ise `ayarlar.ruh_etkisi` tablosu. Kurallar:

- Tepki yoksa EXP yok. Aynı iyi olay dakikada en fazla bir kez EXP verir; farklı olaylar ve farklı eşyalar birbirini beklemez.
- Kötü olay (orta parmak, kızgınlık) EXP düşürmez; kedi sadece küser.
- Uyku, sıkılma ve yokluk EXP'yi değiştirmez.
- Seviyeyi beyin EXP'den kendisi hesaplar (`ayarlar.seviyeler`); B1 değişmez. Yeni kedi 30 EXP ile "Tanıdık" başlar.

Defter yoksa, bozuksa ya da kapı hata verirse beyin çökmez, kedi sıfırdan başlar. Bozuk JSON dosyası silinmez, `.bozuk` uzantısıyla kenara alınır. Kalıcı hafıza için `.env`'e `HAFIZA_DOSYASI=veri/kedi_defteri.json` yaz; boşsa kedi bellekte çalışır ve kapanınca unutur. Bağ sayfası `brain.davranis.bag_durumu()` ile EXP ve seviyeyi okur, kendisi hesaplamaz.

## Claude beyni

Kedi taklit etmez, tepki verir: masa başında uzun saatler çalışan birine arkadaşlık eden bir evcil hayvan gibi davranır. Model `claude-haiku-5-5` (hızlı ve ucuz). Claude 3,5 saniyede cevap vermezse, liste dışı bir duygu ya da 0-1 dışı bir şiddet döndürürse, internet yoksa kural beyni karar verir. Kararın `reason` alanı hangisinin cevap verdiğini gösterir: `[claude] ...` ya da `[kural, zaman aşımı] ...`.

Açmak için repo kökündeki `.env` dosyasına yaz:

```
ANTHROPIC_API_KEY=senin-anahtarın
BEYIN=claude
```

Anahtarsız denemek için `BEYIN=sahte`. Hiç yazmazsan kural beyni çalışır, ekibin kurulumu değişmez.

```powershell
python -m brain.claude_beyin            # sahte Claude ile 8 örnek
python -m brain.claude_beyin --gercek   # gerçek Claude ile 8 örnek
python -m pytest brain/tests            # testler
```


Repo kökünde, Python 3.11 ile:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`contracts/` güncel olmalı. Emin olmak için `git pull origin main` yap.

## Çalıştırma

Repo kökünden çalıştır (`brain` klasörünün içinden değil):

```powershell
python -m brain.kurallar
```

Bu komut sahte bağlamlarla 13 test satırı basar. Terminal paneli küçükse Maximize Panel Size ile büyüt. Her satırda test adı, seçilen duygu, şiddet ve gerekçe görünür. Örnek:

```
gülümseme                    -> happy    0.8  (Kullanıcı gülümsedi)
kalktı, 60 sn sonra          -> idle     0.0  (Kural eşleşmedi ya da süre doldu)
```

Sahte beyin için:

```powershell
python -m brain.tests.fake_brain
```

Başka bir dosyadan kullanmak için:

```python
from brain.kurallar import decide

karar = decide(b1)   # b1: BrainContext, karar: Decision
```

## Kurallar

`decide`, B1'deki `recent_events` listesinin **son** elemanına (en yeni olay) bakar.

| Olay | Duygu | Şiddet | Süre (sn) |
|---|---|---|---|
| `smile` | happy | 0.8 | 5 |
| `yawn` | sleepy | 0.6 | 8 |
| `drowsy` | sleepy | 0.6 | 8 |
| `user_left` | sad | 0.7 | 6 |
| `sad` | sad | 0.7 | 6 |
| `angry` | startled | 0.6 | 5 |
| `surprised` | curious | 0.6 | 5 |
| `user_arrived` | curious | 0.6 | 5 |
| `looking_at_robot_long` | playful | 0.6 | 5 |

Durumsal kısımlar:

- **Süre dolunca idle:** Olayın `ago_s` değeri duygunun süresinden büyükse beyin tekrar tepki vermez ve `idle` döner. Böylece kullanıcı kalkınca kedi 6 saniye üzülür, sonra sakinleşir.
- **Uzun süre kimse yoksa uyku:** Son 5 dakikada hiç olay yoksa ve `user_present_minutes` 0 ise kedi `sleepy` olur (şiddet 0.6, süre 8).
- **Eşleşme yoksa:** Tabloda olmayan bir olay gelirse `Decision.idle()` döner.
- **Hata olursa:** Beyin hata verirse çökmez, `Decision.idle("Hata, bekleme durumu")` döner (Sözleşme B hata kuralı).

## Bilinen sorunlar

- Şiddet ve süre sayıları tahminidir, sözleşmede verilmemiştir. Animasyonlar netleşince ince ayar gerekebilir.
- Sözleşmede "sinirli" diye bir duygu yok. `angry` olayı `startled` duygusuna, `surprised` olayı `curious` duygusuna eşlenir (sahte olay üretecindeki eşlemeyle aynı).
- Aynı anda birden fazla olay varsa sadece en yenisine bakılır, öncelik sırası yoktur.
- Kod hata yakalayıp sessizce `idle` döndüğü için, kodda yazım hatası olursa kedi hata göstermeden `idle` kalır. Testte "Hata, bekleme durumu" yazısı görürsen sebebi budur.
- `tests/fake_brain.py` henüz `Decision` değil düz sözlük döndürür.
- Sahte olay üreteci (`tools/fake_events`) her olayda bağlam kurduğu için "olay yok" durumunu üretmez. O durumu denemek için `kurallar.py`'nin test bloğuna bak.

## İstekler (düşünce balonu)

Hub'daki ihtiyaç çubukları (0 kötü … 1 iyi) eşiğin (0.3) altına düşünce kedi bir şey ister. Beyin sadece kararı ve klip adını verir; Hub o ada göre düşünce balonunu gösterir. Balonun içeriği ve çizimi Hub ekibinindir. Ses yok, kullanıcıya yazı da gösterilmez.

| İhtiyaç | Klip adı | Önerilen balon |
|---|---|---|
| `tokluk` | `mama_isteme` | 🐟 Miyaaav! |
| `su` | `su_isteme` | 💧 Mrrp? |
| `eglence` | `oyun_isteme` | 🧶 Ek-ek-ek! |
| `bakim` | `oksanma_isteme` | ❤️ Prrrr… |
| `enerji` | `uyku_geldi` | 💤 Mmyaahh… |
| `tuvalet` | `kum_kirli` | 💩 Mrrrau… |

Olaylara verilen tepkilerin balonları da Hub'da var olan klip adlarıyla eşlenebilir: karşılama (✨ Mrrrp!), küsme `orta_parmaga_kusup_arkasini_donme` (😾 …), mutluluk (😊 Prrr prrr).

- En düşük ihtiyaç istenir; aynı istek 5 dk dolmadan tekrarlanmaz.
- Uyuyan ya da küs kedi istemez. İstek EXP vermez; karşılanmazsa ceza yok.
- Kullanım: `brain.davranis.istek({"tokluk": 0.2, ...}, zaman)` → `Decision` ya da `None`. Hub'ın bunu beyne nasıl ileteceği (A2 mi B1 mi) Ferhat'ın kararına bağlı.
