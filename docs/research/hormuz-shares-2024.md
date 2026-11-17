# Hormuz shares `g_k` from 2024 imports (ADR 0042 Decision 6)

**Date:** November 17, 2026. `g_k` is each buyer's 2024 import share, by weight, from
origins exporting through the Strait of Hormuz. The H1 and H4 events limit the market's
supply of crude and LNG to each buyer to `(1 − g_k)` × its lagged need. 2024 is before
every holdout month, so no test-month or by-origin value from one is used (TM6).

**Origins counted:** Bahrain (48), Iran (364), Iraq (368), Kuwait (414), Qatar (634),
Saudi Arabia (682) and the United Arab Emirates (784), whole-country. Saudi Arabia's Red
Sea terminals and the UAE's Fujairah terminal ship outside the strait, so these shares
overstate what passes through it; China's imports of Iranian crude are mostly recorded
under other origins, which understates China's crude share. Both are limitations, not
corrections.

| Buyer | Crude (2709) | LNG (271111) | Basis |
| --- | ---: | ---: | --- |
| China | 0.369 | 0.2506 | China's reported imports: crude 553.2 Mt, of which Saudi Arabia 78.6, Iraq 63.8, UAE 35.5, Kuwait 16.0, Qatar 10.2; LNG 76.6 Mt, of which Qatar 18.3, UAE 0.9 |
| United States | 0.0807 | 0.0 | US reported imports: crude 375.7 Mt, of which Saudi Arabia 15.6, Iraq 11.2, UAE 2.3, Kuwait 1.2; LNG 1.9 Mt, none from the Gulf |
| Russia | 0.0 | 0.0 | No 2024 imports reported by Russia; partners report only Kazakhstan's crude to Russia (15.5 Mt), and no LNG |
| Iran | 0.0 | 0.0 | No 2024 imports reported by Iran or by partners |

**Source:** UN Comtrade, annual HS data, 2024, public preview API
(`https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=R&period=2024&cmdCode=C&flowCode=M`,
and for partners' exports `partnerCode=P&flowCode=X`), downloaded November 17, 2026.
Saved copies on the Stetson server under `<data>/raw/hormuz_shares_2024/`:

| File | sha256 |
| --- | --- |
| 156_2709.json | 1bd4a8462a0dea75a0a21fd52c27f80f2006a4cb2c45440af7d528efbdda6f8c |
| 156_271111.json | 32f2e9a51204d03c4d225a14af30ac9974deb824bf16972fe1ded296b752eca9 |
| 842_2709.json | ba03573291a0eeb2a7bfca358c2169991d2f49725bc41f4fc7a48cb152ea8357 |
| 842_271111.json | b8282e2ca37bb91c1d5c61745122f3e0bb3336fe786e8788c841b9fb27cdc9c4 |
| 643_2709.json | f3680a1dd8407c30d82902892c8744a6b5c616f6f817fbcff9545710ea68f763 |
| 643_271111.json | c3e776ec66c37dfeb575ddb3f01ab6f629514979350bc0b302892f98ee740cbb |
| 364_2709.json | c3e776ec66c37dfeb575ddb3f01ab6f629514979350bc0b302892f98ee740cbb |
| 364_271111.json | d5b6bec2ca12c01d3de898153073fea5196e40f417bf4617352282e5478ee1bd |
| mirror_643_2709.json | fff360f066dc5045b291158b70726255effe2bcd06796bc03307e3097612383d |
| mirror_643_271111.json | dd4b059066c27a0375ed17d0ecf893f6152247a369f64239c91d7cbdbd1751eb |
| mirror_364_2709.json | 4a5e638b0ee822382130b4a9684ca9529d854576b80395a0427ba188dfeadcc9 |
| mirror_364_271111.json | 8c14b6fc964a1aadd1cfb6e2cc32068b4d61ccdb5d7e10846e2e2d9a997ae0fd |

Two files share a hash because both responses were empty.
