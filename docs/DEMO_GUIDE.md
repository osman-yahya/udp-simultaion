# BLG 337E Project 1 — Teslim ve Canlı Demo Rehberi

> **Kritik Takvim & Ortam Bilgisi (R&T Asistanı Oğuz Duman Duyurusu)**
> - **Teslim Tarihi:** **29 Kasım 2026 Pazar, saat 23:59**
> - **Canlı Demo:** **30 Kasım 2026 Pazartesi, saat 13:00 — Z21 Laboratuvarı**
> - **Zorunlu Kural:** *"You must demo **exactly the version you submitted** and bring a laptop with your environment set up."*
> - **Platform Notu:** C kodları (`sender`, `receiver`, `emulator`) POSIX API (`pselect`, `clock_gettime`, `getopt_long`) kullandığı için demoyu **Linux** üzerinde (veya macOS / hazır Linux sanal makinesi ya da WSL2 içinde) çalıştırın; demo öncesi laptopta derleyip test edin.

---

## 1. Ninova Teslim Kontrol Listesi (3 Yükleme Alanı)

Ninova'daki **İstenen Dosyalar** bölümünde üç ayrı alan vardır:

| Ninova Alanı | Uzantı | Yüklenecek Dosya | Kaynak / Açıklama |
|---|---|---|---|
| **Technical Report** | `*.pdf` | Overleaf'ten derlenmiş PDF | `report/report.tex` + `report/figures/` (17 vektörel `.pdf` figür dâhil) Overleaf'te derlenir |
| **Protocol Specification** | `*.pdf` | Overleaf'ten derlenmiş PDF | `report/protocol_spec.tex` + `report/figures/fsm/` (6 vektörel `.pdf` FSM dâhil) Overleaf'te derlenir |
| **Source code and the others** | `*.zip` | `< 10 MB` temiz proje arşivi (`.zip`) | Tüm kaynak kodları, testler, `.tex` raporlar, vektörel figürler, `data/testfile.bin` ve deney log/CSV özetleri (Ninova 50 MB limiti için `runs/**/received.bin` kopyaları hariç) |

### Temiz `< 50 MB` (`~10 MB`) `.zip` Paketleme Komutları
Depodaki `runs/` altında her deney koşusu için kopyalanan `received.bin` dosyaları rastgele baytlardan oluştuğu için zip ile sıkışmaz ve tek başına ~44 MB yer tutarak toplam `.zip` boyutunu ~53.7 MB'a çıkarır (Ninova'nın 50 MB sınırını aşar). Tüm kodları, `.tex` raporları ve `.log`/`.csv` ölçüm kanıtlarını koruyup `runs/**/received.bin` dosyalarını dışlayarak ~9.9 MB arşiv alabilirsiniz:

```sh
# Seçenek A (Linux/macOS/WSL/Git Bash - zip kuruluysa)
make clean
git ls-files | grep -vE '^runs/.*/received\.bin$' | zip -9 -@ blg337e_project1_submission.zip

# Seçenek B (Her platform - yalnızca Python 3 yeterli)
python3 -c "import subprocess, zipfile; files = [f for f in subprocess.check_output(['git','ls-files'], text=True).splitlines() if not (f.startswith('runs/') and f.endswith('/received.bin'))]; zf = zipfile.ZipFile('blg337e_project1_submission.zip','w',zipfile.ZIP_DEFLATED,compresslevel=9); [zf.write(f) for f in files]; zf.close(); print(f'Wrote {len(files)} files')"
```
> **İpucu:** `git ls-files` yalnızca repoya commit edilmiş temiz dosyaları paketler; `bin/`, `*.o`, geçici dosyalar veya `.git/` klasörü arşive girmez. Sonrasında demo yapacağınız klasör de aynı `HEAD` commit'inde kalmalıdır.

---

## 2. Demo Öncesi 2 Dakikalık Hazırlık Kontrolü

Z21'deki demo saatinden önce laptopta repo kök dizininde aşağıdaki komutları çalıştırıp her şeyin yeşil olduğunu doğrulayın:

```sh
make clean && make
make test
```

Beklenen doğrulamalar:
1. `bin/sender`, `bin/receiver`, `bin/emulator` uyarı vermeden (`-Wall -Wextra -Werror` ile) derlenir.
2. `bin/unit_tests`: `585,551` birim testi kontrolünün tamamı geçer (CRC-32 test vektörü + 8.272 tek-bit hata testi, wire encode/decode, `fwd()` modüler mesafe, SR/GBN pencere sınıflandırma, RFC 6298 + Karn RTO matematiği).
3. `tests/integration.sh`: `18` uçtan uca entegrasyon testinin tamamı geçer (SW/GBN/SR ideal & kayıplı transfer, `CONFIG_MISMATCH` exit 1, bozuk paket düşürme, `LINGER` final ACK kaybı kurtarma, deterministik tekrar ve `k=3` dizi numarası sınırı testleri).

---

## 3. Canlı Demo Akışı (5 Dakikalık Örnek Senaryo)

Asistanların üç temel beklentisi: *(1) Güvenilir UDP transferini canlı çalıştırmak, (2) Parametreleri değiştirip tekrar çalıştırmak, (3) Tasarım kararlarını ve ağ bozulmalarını kod üzerinden açıklamak.*

### Aşama 1: 3 Ayrı Terminalde Manuel Çalıştırma + SHA-256 Doğrulaması
İlk olarak protokolün tek bir süreç değil, gerçekten 3 ayrı UDP süreciyle çalıştığını göstermek en temiz yoldur:

- **Terminal 1 — Receiver (önce açılır, Port 7000):**
  ```sh
  ./bin/receiver --port 7000 --out /tmp/demo_rx.bin --arq sr --window 16 --k 7 --payload 1024 --log /tmp/demo_r.log
  ```
- **Terminal 2 — Emulator (Port A=6000 ↔ Port B=6001):**
  ```sh
  ./bin/emulator --scenario scenarios/baseline.txt --set loss_data=0.05 --set corrupt=0.02 --seed 1 --log /tmp/demo_e.log
  ```
- **Terminal 3 — Sender + Bütünlük Kontrolü:**
  ```sh
  ./bin/sender --file data/testfile.bin --emu 127.0.0.1:6000 --arq sr --window 16 --k 7 --payload 1024 --log /tmp/demo_s.log
  sha256sum data/testfile.bin /tmp/demo_rx.bin
  ```
Her iki SHA-256 özetinin birebir eşleştiğini gösterin (`b2c14135bd8cb46c01c1a3be12b074b064537e728f202eaa1e465139b1538bab`).

### Aşama 2: Parametre Değiştirip Tek Komutta Kıyaslama (`helper/try.sh`, `helper/compare.sh`)
Asistan *"Şimdi Go-Back-N'e geç, pencereyi küçült, kayıp/bozulma oranını artır, seed değiştir"* dediğinde:

```sh
# 1. Baseline vs. GBN W=8, %10 DATA kaybı, seed=3
./helper/try.sh gbn 8 loss=0.1 seed=3

# 2. Stop-and-Wait + ilk 30 olayın zaman çizelgesi (RETX, TIMEOUT, CORRUPT görünür)
./helper/try.sh sw corrupt=0.05 timeline=30

# 3. SW, GBN ve SR protokollerini aynı bozulma altında yan yana kıyasla
./helper/compare.sh 16 loss=0.05
./helper/compare.sh 8 reorder=0.05
./helper/compare.sh 8 preset=chaos seed=2

# 4. Özel payload, k veya bant genişliği / gecikme testi
./helper/try.sh sr 8 payload=512 k=6 delay=50 jitter=5 loss=0.03
```

Tam detaylı çalıştırma (`scripts/run_one.sh` + otomatik `analysis/metrics.py` özeti):
```sh
./scripts/run_one.sh --dir /tmp/demo_custom \
  --arq gbn --window 8 --k 5 --payload 512 --seed 42 \
  --set rate_bps=500000 --set delay_ms=40 --set loss_data=0.05 --set loss_ack=0.05
```

### Aşama 3: Experiment 5 — Dizi Numarası Sınırını Canlı Kırma (`W_limit` vs `W_limit + 1`)
En etkileyici canlı demo adımlarından biri, yalnızca pencereyi `1` artırarak deterministik biçimde veri bozulmasını (aliasing) göstermektir:

```sh
# Selective Repeat (k=3, M=8): Güvenli sınır W <= 2^(k-1) = 4
./helper/try.sh sr 4 k=3 preset=seqlimit_sr_k3     # integrity=yes (SHA-256 eşleşir)
./helper/try.sh sr 5 k=3 preset=seqlimit_sr_k3     # integrity=no  (deterministik aliasing bozulması!)

# Go-Back-N (k=3, M=8): Güvenli sınır W <= 2^k - 1 = 7
./helper/try.sh gbn 7 k=3 preset=seqlimit_gbn_k3   # integrity=yes (SHA-256 eşleşir)
./helper/try.sh gbn 8 k=3 preset=seqlimit_gbn_k3   # integrity=no  (deterministik aliasing bozulması!)
```

### Aşama 4 (Opsiyonel): Görsel Paket / Zaman Çizelgesi İncelemesi
İhtiyaç olursa `helper/server.py` başlatılıp tarayıcıdan interaktif oyun alanı veya `docs/explainer.html` açılabilir.

---

## 4. C Kaynak Kod Navigasyon Haritası ("Kodun Neresinde?")

Asistan *"CRC-32'yi nerede hesaplıyorsunuz?"*, *"SR pencere kaydırma nasıl?"* veya *"RTO backoff'u nerede yapıyorsunuz?"* diye sorduğunda doğrudan açacağınız dosya ve fonksiyonlar:

| Konu | Dosya | Fonksiyon & Satır No | Ne Yapar? |
|---|---|---|---|
| **IEEE 802.3 CRC-32** | `src/common/proto.c` | `crc_init` (L11), `crc32_ieee` (L22) | Polinom `0xEDB88320`, 256-girişli tablo, zlib olmadan sıfırdan CRC-32. |
| **Header Serialize / Decode** | `src/common/proto.c` | `pkt_encode` (L45), `pkt_decode` (L58) | Big-endian 10 B header (`put16`/`put32`), 4 adımlı doğrulama sırası (`size>=10`, `len==size-10`, `crc32`, `type` & `num < 2^k`). |
| **`START` Payload** | `src/common/proto.c` | `start_encode` (L113), `start_decode` (L123) | 14 B `START` gövdesi (`file_size`, `arq`, `k`, `W`, `max_payload`). |
| **Modüler Pencere & Aliasing** | `src/common/proto.c` | `sr_sender_map` (L146), `gbn_sender_map` (L153), `sr_receiver_classify` (L159) | `fwd(a,b)` hesabı ve SR alıcıda önce yeni pencerenin (`off < W`) kontrol edilmesi. |
| **RFC 6298 & Karn RTO** | `src/common/proto.c` | `rto_init` (L178), `rto_sample` (L187), `rto_backoff` (L203), `rto_reset_backoff` (L209) | $\alpha=1/8, \beta=1/4$, clamp `[rto_min, rto_max]`, `2*RTO` backoff ve `--backoff-reset` desteği. |
| **Deterministik `splitmix64`** | `src/common/util.c` | `splitmix64` (L76), `rng_unit` (L84) | Counter-based PRNG çekirdekleme ve `[0,1)` uniform dağılım. |
| **`pselect()` Zamanlama** | `src/common/util.c` | `wait_readable` (L131) | Çift soket dinleme ve alt-milisaniye deadline uyandırması. |
| **Gönderici Döngüsü & Timeout** | `src/sender.c` | `handshake` (L174), `send_data` (L149), `take_sample` (L164), `on_ack` (L223), `check_timeouts` (L285), `main` (L322) | Handshake RTO izolasyonu, Karn kuralı (`!pkt[n].retx`), SR yalnızca `n == base` iken `rto_backoff`, GBN tam pencere tekrar iletimi. |
| **Alıcı & `LINGER` / `CONFIG_MISMATCH`** | `src/receiver.c` | `on_start` (L128), `on_data_sr` (L159), `on_data_gbn` (L189), `write_file` (L84), `main` (L213) | Parametre uyuşmazlığında exit 1, SR OOO tamponlama + ardışık teslim, GBN in-order kontrolü, `LINGER` ve `idle_timeout = 150 s`. |
| **Emülatör 7 Aşamalı Pipeline** | `src/emulator.c` | `set_key` (L76), `parse_rule` (L106), `enqueue` (L305), `flip_bit` (L357), `on_datagram` (L365), `deliver due` (`deliver_due` L451), `main` (L498) | Kural eşleme, olasılıksal kayıp/bozulma/kopya/sıra bozma, FIFO kuyruk (`tx_end`), sırayı bozmayan jitter, min-heap + `--spin-us` / 2 ms sleep slicing. |

---

## 5. Tasarım Tercihleri & Ağ Bozulmalarına Protokol Tepkisi Özeti

| Ağ Bozulması (%5, `seed=1`) | Stop-and-Wait (`W=1`) | Go-Back-N (`W=16`) | Selective Repeat (`W=16`) | Neden? |
|---|---|---|---|---|
| **Packet Loss (`loss_data`)** | %7.58–%11.42 ovh, çok yavaş ($T \approx 17.5\text{ s}$ / $20.4\text{ s}$) | %50–%60.25 ovh (her timeout'ta 16 paket RETX), default 6.43–8.95 s (saf RFC: **308.15 s**!) | %7.58–%11.42 ovh, SW'den 4.2–5.2× hızlı (3.39–4.85 s) | SR yalnızca kayıp paketi yineler ve sağlamları boru hattında ilerletir; GBN tüm pencereyi tekrarlar. |
| **Bit Corruption (`corrupt`)** | 29 timeout (%10.18 ovh) | 8 timeout (128 retx, %33.3 ovh) | 29 timeout (%10.18 ovh, 3.45 s) | CRC-32 bozuk DATA/ACK'yi sessizce düşürür; GBN kaybolan bozuk ACK'ları sonraki kümülatif ACK ile kurtarır. |
| **Reordering (`reorder`)** | 100 ms `reorder_hold_max_ms` gecikmeye dönüşür (15.03 s, 1 spurious TO) | **Çok pahalı:** 309 `DISCARD`, %54.69 ovh (saf RFC'de 81.73 s) | **0 retx, %98.13 verimlilik** (2.158 s) | SR sırasız gelenleri tamponlar; GBN yalnızca `expected` kabul ettiği için öne geçeni ve arkadakileri atar. |
| **Duplication (`duplicate`)** | 0 retx (12.43 s) | 0 retx, 2.249 s (%94.16) | 0 retx, 2.249 s (%94.16) | Üçü de mükerreri tanıyıp re-ACK ile atar; tek maliyet 11 fazladan paketin $11 \times 8.272 = 91\text{ ms}$ hat işgalidir. |
| **ACK Loss (`loss_ack`)** | 8 timeout, 8 spurious retx | **0 retx, %98.13 verimlilik** | 8 timeout, 8 spurious retx (`retx_already_received=8`) | GBN kümülatif ACK sayesinde kayıp ACK'yı sonraki ACK ile ücretsiz telafi eder; SR/SW paket bazlı ACK bekler. |

---

## 6. Sık Sorulabilecek Hoca / Asistan Soruları ve Net Cevapları

1. **"Neden 3 ayrı process yaptınız? Alıcı neden göndericinin adresini bilmiyor?"**
   - Tüm veri ve ACK paketlerinin mutlaka emülatörden geçmesini garanti altına almak için. Alıcı yalnızca emülatörün B soketine (`6001`) cevap verir; gönderici A soketinden (`6000`) bağlanır. Böylece protokol emülatörü atlayamaz.

2. **"C struct'ını doğrudan `sendto()` ile göndermek yerine neden byte-by-byte serileştirme yaptınız?"**
   - C struct'larında derleyici hizalama boşluğu (*padding*) ve mimari endianness farkları vardır. `src/common/proto.c` içinde büyük-endian (`uint16`/`uint32`/`uint64`) açık serileştirme ile platformdan bağımsız tam 10 B wire format garantilenir.

3. **"UDP zaten checksum yapıyor; neden kendi CRC-32'nizi yazdınız ve doğrulamasını nasıl yaptınız?"**
   - Emülatör bit bozmasını (`flip_bit`) **UDP katmanının üstünde, uygulama payload'ında** yapıyor; gönderen/alan arasındaki OS UDP checksum'ı bozuk baytların yeni toplamını hesaplayıp geçerli sayar. Bu yüzden `0xEDB88320` tabanlı IEEE 802.3 CRC-32'yi `zlib` kullanmadan yazdık; `CRC("123456789") = 0xCBF43926` ve 1034 B paketteki tüm 8.272 bitin tek-bit bozulma unit testleriyle doğruladık.

4. **"Header'daki `RETX` bayrağını protokol mantığı kullanıyorsa hile olmaz mı?"**
   - Protokol mantığı (`sender` / `receiver` durum makineleri) `RETX` bitini **kesinlikle okumaz ve kullanmaz** (yalnızca gönderici log/ölçüm etiketi olarak yazar). Emülatör de yalnızca `SCHED` satırlarına `retx=0/1` düşerek Link Utilization metriğinin *"yalnızca yeni veri iletim süresi"* tanımını ölçebilmemizi sağlar.

5. **"`START` / `START_ACK` el sıkışması neden gerekli? Bitim işareti olarak özel bir bayrak yetmez miydi?"**
   - Sıra numaraları mod $2^k$ döndüğü için ($k=7$ iken 256 paket, 128 numara) tek başına `seq` dosya sonunu söyleyemez. Ayrıca `START`, `file_size`, `arq`, `k`, `W`, `max_payload` parametrelerini taşır; uyumsuzluk varsa alıcı sessizce yanlış dosya yazmak yerine `CONFIG_MISMATCH` (exit 1) ile hemen hata verir.

6. **"Neden handshake sırasında RTT örneği almıyorsunuz?"**
   - `START`/`START_ACK` boş kuyruktan geçtiği için ~40 ms görünür. Ancak büyük pencereli veri fazında ($W=16, 32, 64$) ilk pencere hemen emülatör kuyruğu oluşturur; küçük handshake RTT'sinden beslenen dar bir RTO anında gereksiz timeout patlamasına (*spurious timeout*) yol açardı.

7. **"İdeal ağda (Exp 1) tam hat doygunluğu neden `W = 6`da başlıyor?"**
   - $T_{\text{DATA}} = 1034 \times 8 / 10^6 = 8.272\text{ ms}$, $\text{RTT}_0 = 8.272 + 40 + 0.080 = 48.352\text{ ms}$. Bant genişliği-gecikme çarpımı $W^* = \lceil 48.352 / 8.272 \rceil = \lceil 5.845 \rceil = 6$ pakettir. $W \ge 6$ olduğunda hat %98.14 tavanına oturur (`ACK` trafiği geri kanalda olduğu için ileri kanal tavanı $(256 \times 8.272) / 2157.71 = \%98.14$). Daha büyük $W$ sadece kuyrukta bekleyen paket sayısını ve ortalama RTT'yi artırır (Little Yasası: $\text{RTT} \approx W \cdot T_{\text{DATA}}$).

8. **"İdeal ağda kayıp yokken SR `W = 32` (Exp 1) ve `W = 64` (Exp 3, `d=20`) neden spurious timeout yaşadı?"**
   - İlk pencerenin ilk paketleri boş kuyrukta $\sim 48.6\text{ ms}$ ölçünce RTO alt sınır olan `rto_min = 200 ms`'ye iner. Aynı burst'ün devamındaki paketler $32 \times 8.272 = 264.7\text{ ms}$ (veya $64 \times 8.272 = 529.4\text{ ms}$) kuyruk gecikmesi görür ve SRTT yeterince hızlı yükselemeden zamanlayıcıları dolar. GBN'de görülmez çünkü GBN'nin tek base zamanlayıcısı her ilerleyen kümülatif ACK'da yeniden başlar.

9. **"Neden `rto_min = 200 ms`, `idle_timeout = 150 s` ve `--backoff-reset 1` seçtiniz?"**
   - `rto_min = 200 ms`: RFC 6298'deki 1 s önerisi 48 ms'lik RTT'de adaptif RTO takibini tamamen gizlerdi; 200 ms Linux TCP (`TCP_RTO_MIN`) standardıdır.
   - `idle_timeout = 150 s`: Gönderici `rto_max = 60 s` backoff'a çıktığında alıcının 60. saniyede erken pes etmemesi için `> 60 s` olmalıdır (Exp 5 `gbn_k4_w1` deneyinde 16 ardışık ACK kaybında birebir gözlemlendi).
   - `--backoff-reset 1`: Saf RFC 6298 + Karn'da (`--backoff-reset 0`), GBN timeout sonrası penceredeki tüm paketler RETX olduğundan Karn kuralı nedeniyle uzun süre valid sample alınamaz ve RTO 60 s'ye yapışıp %10 kayıplı transferi 308.15 saniyeye uzatır (16 paketin sağlam geçme olasılığı $0.9^{16} \approx \%18.5$). `base` ilerlediğinde sadece backoff çarpanını sıfırlamak Karn örneklemesini bozmadan yapay kilitlenmeyi çözer; her iki konfigürasyonun sonuçları da raporda yan yana sunulmuştur.

10. **"Exp 3'te GBN çalıştırılmadı; çalıştırılsaydı nasıl davranırdı?"**
    - Exp 3'te kayıp yoktur ve emülatör `deliver_at = max(deliver_at, last_deliver_at)` kuralıyla jitter altında paket sırasını hiç bozmaz. Bu yüzden GBN alıcısı hiç paket atmaz ve `W=16` / `W=64` (`64 <= 127`) için SR ile neredeyse birebir aynı süre ve verimlilik elde edilir (tek fark `W=64` küçük `d` değerlerinde GBN zamanlayıcısı ilerleyen ACK ile sıfırlandığından spurious timeout'ların çok daha nadir olmasıdır).

11. **"Exp 5'te sınırlar neden GBN için $2^k-1$, SR için $2^{k-1}$? Ve SR `W=5` iken neden kilitlenmedi de dosya bozuldu?"**
    - Tüm pencere $[b, b+W)$ alıcıya ulaşıp tüm ACK'lar kaybolursa gönderici aynı $W$ numarayı yineler. GBN alıcısı yalnızca $(b+W)\bmod 2^k$'yı beklediğinden eski numaraların bununla çakışmaması için $W \le 2^k - 1$ gerekir. SR alıcısı yeni $[b+W, b+2W)$ penceresini kabul ettiğinden toplam $2W$ ardışık tamsayının çakışmaması için $2W \le 2^k \iff W \le 2^{k-1}$ gerekir.
    - `sr_receiver_classify` içinde **önce güncel pencere (`off < W`)** kontrol edildiği için taşma anında eski tekrar iletim yeni paket sanılıp alıcı dosya tamponunda yanlış ofsete yazılır; bu da ders kitabındaki klasik aliasing bozulmasını SHA-256 uyuşmazlığıyla deterministik olarak kanıtlar.

12. **"Son ACK kaybolursa gönderici veya alıcı takılı kalmıyor mu?"**
    - Alıcı tüm paketleri alıp dosyayı yazdıktan sonra `--linger-ms 3000` (3 s) boyunca `LINGER` durumunda bekler; bu sürede gelen geç DATA tekrarlarına re-ACK gönderir ve gönderici temizce `DONE` olur.

13. **"Emülatör neden aynı `seed` ile farklı zamanlamalarda bile deterministik kalıyor?"**
    - Global PRNG state paylaşmak yerine her yöndeki i-inci paket için `splitmix64(seed ^ (dir << 56) ^ i)` ile bağımsız üreteç kurup 6 sabit karar çekiyoruz. Bir timeout zamanı birkaç milisaniye kaysa bile i-inci paketin kayıp/bozulma kaderi değişmez.

---

## 7. Demo Sırasında Hızlı Sorun Giderme

- **Port zaten kullanımda (`bind: Address already in use`):** Önceki denemeden arka planda süreç kalmış olabilir: `pkill -f "bin/(sender|receiver|emulator)"`.
- **Receiver'a bağlantı gitmiyor:** Her zaman önce `receiver` (port 7000), sonra `emulator` (6000/6001), en son `sender` başlatın (`scripts/run_one.sh` ve `helper/try.sh` bunu otomatik yapar).
- **Windows'tasınız / `make` çalışmıyor:** Demo oturumu Linux/macOS POSIX ortamı içindir; Windows'ta WSL2 (Ubuntu) içine geçip repo dizininde `make clean && make && make test` çalıştırın.
