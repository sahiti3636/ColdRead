# Mask review

`c` = the byte is the same in all 8 samples, `V` = it differs. Check the mask row against the
columns above it, then check that the text shown to the model says the same thing.

## fmt_0001 (fixed_header, LE)

File length field:
```
sample  bytes 4-5  as LE  as BE  actual file size
     1      a3 00    163  41728               163
     2      80 00    128  32768               128
     3      49 01    329  18689               329
     4      7b 00    123  31488               123
     5      69 00    105  26880               105
     6      68 01    360  26625               360
     7      a0 00    160  40960               160
     8      90 00    144  36864               144
```
From the start:
```
offset    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20  21  22  23
sample1  59  5a  55  44  a3  00  f5  b4  f9  b8  01  00  10  15  9a  1b  38  72  d8  87  6e  11  20  1a
sample2  59  5a  55  44  80  00  4d  b2  f4  a8  01  04  00  82  2e  e3  e3  e4  57  11  ac  dc  48  57
sample3  59  5a  55  44  49  01  f4  2c  d7  a7  01  00  10  3c  52  6e  49  44  de  5e  d2  ec  52  cd
sample4  59  5a  55  44  7b  00  c0  99  79  36  01  00  10  ad  0f  3f  93  ad  25  06  0b  5e  27  b8
sample5  59  5a  55  44  69  00  c7  c4  87  bc  01  04  00  35  51  61  80  37  7c  c3  d6  c9  1a  5e
sample6  59  5a  55  44  68  01  42  fb  ef  34  01  00  10  5d  6e  80  05  01  d4  58  75  2f  44  a7
sample7  59  5a  55  44  a0  00  0e  87  4d  11  01  04  00  3a  76  1a  24  8d  b2  eb  86  1e  d8  80
sample8  59  5a  55  44  90  00  d3  5e  36  a6  01  04  00  f5  56  db  0c  12  73  50  0b  f6  6d  42
mask      c   c   c   c   V   V   V   V   V   V   c   V   V   V   V   V   V   V   V   V   V   V   V   V
```
From the end:
```
offset  -16 -15 -14 -13 -12 -11 -10  -9  -8  -7  -6  -5  -4  -3  -2  -1
sample1  58  c2  22  72  e5  b6  d2  90  f2  e4  15  40  40  9c  b2  73
sample2  38  52  7b  fa  67  6d  36  b9  02  d6  f0  c3  2f  5e  a4  c8
sample3  b9  23  c7  06  69  17  ad  13  d0  56  07  82  ea  80  1a  39
sample4  f2  fb  c2  c9  dc  88  5a  92  16  c5  ea  62  2d  a2  d8  79
sample5  15  33  8c  4f  f9  fd  2d  8c  87  67  a1  1c  9b  3e  c5  44
sample6  5c  0f  c9  3c  c3  ce  9f  cf  e3  a4  e5  74  08  37  bd  c0
sample7  f7  06  10  e7  a7  7a  17  d7  0f  dc  fa  8d  b7  03  48  01
sample8  8d  90  0d  94  ab  a2  2e  60  d7  37  38  30  a3  dc  c2  6a
mask      V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
What the model sees:
```
Aligned from the start: bytes 0-3 constant, 4-9 varying, 10 constant, 11-104 varying
Aligned from the end (-1 is the last byte): bytes -105..-1 varying
```

## fmt_0002 (fixed_header, BE)

File length field:
```
sample  bytes 4-5  as LE  as BE  actual file size
     1      00 56  22016     86                86
     2      00 93  37632    147               147
     3      00 8c  35840    140               140
     4      01 2b  11009    299               299
     5      00 81  33024    129               129
     6      00 b8  47104    184               184
     7      00 7b  31488    123               123
     8      01 3b  15105    315               315
```
From the start:
```
offset    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20  21  22  23
sample1  42  51  52  52  00  56  00  4c  08  04  9f  aa  13  bb  72  d0  f1  7b  2f  96  2e  8b  f7  12
sample2  42  51  52  52  00  93  00  89  08  05  75  f2  0c  ad  9d  a0  ad  cc  e2  bd  43  53  a3  50
sample3  42  51  52  52  00  8c  00  82  08  04  3f  e5  41  3f  1d  4e  39  9c  72  20  45  10  80  cb
sample4  42  51  52  52  01  2b  01  21  08  05  10  e2  89  7e  6d  e7  94  1a  4a  e5  9f  a5  f6  1c
sample5  42  51  52  52  00  81  00  77  08  05  db  06  3b  9d  a0  c7  56  67  46  a6  03  b5  b3  36
sample6  42  51  52  52  00  b8  00  ae  08  05  03  90  93  85  9e  06  5e  f3  a8  7b  ab  30  d9  93
sample7  42  51  52  52  00  7b  00  71  08  04  46  4d  8c  ee  80  cf  6f  56  5c  5f  eb  63  44  4f
sample8  42  51  52  52  01  3b  01  31  08  04  b0  ad  b5  1c  ff  1e  b1  11  35  f3  fa  42  63  0f
mask      c   c   c   c   V   V   V   V   c   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
From the end:
```
offset  -16 -15 -14 -13 -12 -11 -10  -9  -8  -7  -6  -5  -4  -3  -2  -1
sample1  77  47  18  94  e1  97  1b  b1  81  28  0c  d9  c8  86  6d  2d
sample2  b5  3b  9c  fd  08  3a  a5  c3  90  e4  f3  f4  8e  2a  1b  8b
sample3  61  97  30  5b  a6  98  2c  de  d8  c3  61  31  12  9c  ef  4e
sample4  c1  d3  d9  05  9b  ec  df  6e  81  12  ac  cf  72  db  a4  58
sample5  3c  63  44  26  c6  df  7c  54  ee  19  1f  91  30  d7  ce  2b
sample6  93  0c  2a  d5  16  1c  76  46  d8  50  73  2e  92  08  a5  f9
sample7  46  75  79  f3  23  79  1a  82  8b  25  b9  03  e4  73  e0  c1
sample8  7c  a3  51  b1  12  43  6b  2e  b1  ea  91  84  fa  78  3f  26
mask      V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
What the model sees:
```
Aligned from the start: bytes 0-3 constant, 4-7 varying, 8 constant, 9-85 varying
Aligned from the end (-1 is the last byte): bytes -86..-1 varying
```

## fmt_0004 (fixed_header, BE)

File length field:
```
sample  bytes 4-5  as LE  as BE  actual file size
     1      00 c2  49664    194               194
     2      01 3c  15361    316               316
     3      00 7a  31232    122               122
     4      00 a5  42240    165               165
     5      01 40  16385    320               320
     6      00 54  21504     84                84
     7      00 a9  43264    169               169
     8      00 b1  45312    177               177
```
From the start:
```
offset    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20  21  22  23
sample1  56  58  54  5a  00  c2  03  00  01  01  00  b6  73  7c  dc  9c  84  7c  bf  eb  aa  bd  0e  d3
sample2  56  58  54  5a  01  3c  03  00  01  01  01  30  f1  91  66  c0  f9  92  00  fb  62  df  2d  29
sample3  56  58  54  5a  00  7a  03  00  01  07  00  6e  6a  47  6b  4c  46  a6  a8  e5  54  18  38  2b
sample4  56  58  54  5a  00  a5  03  40  00  01  00  99  f5  24  bf  00  42  2c  97  a6  5e  09  7b  8f
sample5  56  58  54  5a  01  40  03  40  00  04  01  34  38  ed  cf  79  61  8b  ba  7c  6d  65  d7  a2
sample6  56  58  54  5a  00  54  03  40  00  06  00  48  23  a0  d7  7a  c4  7f  04  59  8e  e3  47  36
sample7  56  58  54  5a  00  a9  03  40  00  04  00  9d  cb  68  cc  b1  42  d6  ca  7d  50  21  38  1f
sample8  56  58  54  5a  00  b1  03  00  01  07  00  a5  45  1b  29  2e  3a  81  31  94  58  d0  51  85
mask      c   c   c   c   V   V   c   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
From the end:
```
offset  -16 -15 -14 -13 -12 -11 -10  -9  -8  -7  -6  -5  -4  -3  -2  -1
sample1  d2  60  a2  46  01  58  c9  1b  0a  c7  06  0c  15  bb  c2  3c
sample2  a2  d8  ec  ce  5d  25  dc  b5  a7  95  22  49  9b  db  7d  04
sample3  b8  f9  f4  7c  58  98  c2  09  a6  1b  db  48  dc  d6  72  03
sample4  d7  f0  06  c8  17  38  61  89  b2  fc  ef  f1  2c  df  06  b4
sample5  c4  8f  df  15  fb  b5  5c  a9  56  65  a7  d6  76  2f  67  19
sample6  46  6f  9a  2f  b5  18  5f  29  72  11  08  29  eb  54  de  53
sample7  f8  f3  62  0f  06  2d  d7  68  bd  a4  4f  f5  a2  b2  89  8f
sample8  1a  d4  16  72  a1  5b  b4  c5  36  a3  a8  05  6d  a9  03  12
mask      V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
What the model sees:
```
Aligned from the start: bytes 0-3 constant, 4-5 varying, 6 constant, 7-83 varying
Aligned from the end (-1 is the last byte): bytes -84..-1 varying
```

## fmt_0005 (lp_string, LE)

File length field:
```
sample  bytes 4-5  as LE  as BE  actual file size
     1      5d 00     93  23808                93
     2      40 01    320  16385               320
     3      c3 00    195  49920               195
     4      68 00    104  26624               104
     5      54 00     84  21504                84
     6      81 01    385  33025               385
     7      6a 00    106  27136               106
     8      52 00     82  20992                82
```
From the start:
```
offset    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20  21  22  23
sample1  54  59  4e  47  5d  00  0d  41  54  6d  35  69  6b  6b  51  66  71  6b  79  64  f7  46  5a  3d
sample2  54  59  4e  47  40  01  21  37  31  58  38  50  37  4b  2e  31  71  2e  6f  4f  5a  7a  58  46
sample3  54  59  4e  47  c3  00  a2  42  33  4c  39  4f  4d  78  67  70  78  64  68  73  4d  69  4c  49
sample4  54  59  4e  47  68  00  06  6b  62  6c  33  31  6f  ae  f2  17  34  2d  f1  6b  83  0c  7a  1d
sample5  54  59  4e  47  54  00  0e  59  7a  69  62  55  64  47  79  7a  56  59  39  6d  70  c0  46  cd
sample6  54  59  4e  47  81  01  99  58  4b  49  4c  6d  69  36  63  66  5f  6c  38  68  70  6a  71  33
sample7  54  59  4e  47  6a  00  53  39  66  53  70  72  57  48  71  4f  35  6e  37  79  6e  6e  77  50
sample8  54  59  4e  47  52  00  33  59  33  55  53  43  20  61  35  52  48  51  4b  4a  2d  46  4d  78
mask      c   c   c   c   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
From the end:
```
offset  -16 -15 -14 -13 -12 -11 -10  -9  -8  -7  -6  -5  -4  -3  -2  -1
sample1  2d  cf  d1  c2  84  df  2e  97  c7  77  0b  b1  27  58  ca  59
sample2  11  3d  68  9b  b2  d3  b6  ec  3e  5b  45  f4  c4  67  c4  38
sample3  77  75  a5  bf  8d  c5  a9  ce  03  6c  2a  fc  bf  dc  88  a5
sample4  93  d8  d6  00  bb  72  69  22  72  7e  4c  27  3a  39  12  b3
sample5  d6  69  10  07  96  52  06  01  f6  41  10  73  d3  23  85  68
sample6  fa  46  ca  84  3f  cb  a4  da  7c  2d  c0  f7  e2  92  c1  9b
sample7  7f  9b  d9  c6  11  0f  80  b9  a7  15  d8  d1  24  0c  db  e2
sample8  cb  b3  03  9d  0e  6b  89  a9  78  45  24  11  03  aa  08  f9
mask      V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
What the model sees:
```
Aligned from the start: bytes 0-3 constant, 4-81 varying
Aligned from the end (-1 is the last byte): bytes -82..-1 varying
```

## fmt_0017 (fixed_array, LE)

File length field:
```
sample  bytes 4-5  as LE  as BE  actual file size
     1      5b 00     91  23296                91
     2      8c 00    140  35840               140
     3      9f 00    159  40704               159
     4      1c 01    284   7169               284
     5      26 01    294   9729               294
     6      99 00    153  39168               153
     7      83 00    131  33536               131
     8      52 00     82  20992                82
```
From the start:
```
offset    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20  21  22  23
sample1  4a  59  41  51  5b  00  77  e9  02  77  11  02  77  06  06  77  5e  02  77  ee  06  77  1d  06
sample2  4a  59  41  51  8c  00  77  57  02  77  dc  02  77  c0  02  77  7d  06  77  a8  02  77  3a  02
sample3  4a  59  41  51  9f  00  77  c3  02  77  73  06  77  45  06  77  40  06  77  39  02  77  ae  06
sample4  4a  59  41  51  1c  01  77  06  06  77  7a  02  77  7c  06  77  a1  06  77  08  02  77  a9  06
sample5  4a  59  41  51  26  01  77  2a  02  77  dd  06  77  8d  06  77  08  06  77  65  06  77  9a  02
sample6  4a  59  41  51  99  00  77  e6  06  77  c8  06  77  14  06  77  a3  02  77  9e  06  77  92  06
sample7  4a  59  41  51  83  00  77  b4  06  77  cf  06  77  13  06  77  a2  06  77  a1  02  77  30  06
sample8  4a  59  41  51  52  00  77  fa  02  77  89  02  77  18  02  77  5c  06  77  ed  02  77  73  06
mask      c   c   c   c   V   V   c   V   V   c   V   V   c   V   V   c   V   V   c   V   V   c   V   V
```
From the end:
```
offset  -16 -15 -14 -13 -12 -11 -10  -9  -8  -7  -6  -5  -4  -3  -2  -1
sample1  50  09  c5  5f  8f  8f  db  c3  72  8b  98  78  b0  cb  a9  53
sample2  cc  40  79  12  15  01  7d  1c  ae  48  1b  3c  45  45  2c  d5
sample3  24  5b  5c  89  75  a8  73  f4  7f  f6  bb  c5  a1  5c  7e  c0
sample4  6d  51  e2  ea  eb  d4  ef  b6  4e  c4  5d  a1  94  19  50  e5
sample5  d6  5d  a8  08  0e  b8  dc  b3  07  72  80  0a  a8  d9  06  90
sample6  a6  bf  0e  a0  60  f7  b3  83  7c  24  42  3d  51  9c  55  db
sample7  8e  3f  d1  20  1b  52  21  2d  b6  d7  d7  3b  3e  92  98  5c
sample8  d0  8a  e9  73  6a  ee  ca  3c  97  4c  2c  b9  57  c6  50  4b
mask      V   V   V   V   V   V   V   V   V   V   V   V   V   V   V   V
```
What the model sees:
```
Aligned from the start: bytes 0-3 constant, 4-5 varying, 6 constant, 7-8 varying, 9 constant, 10-11 varying, 12 constant, 13-14 varying, 15 constant, 16-17 varying, 18 constant, 19-20 varying, 21 constant, 22-81 varying
Aligned from the end (-1 is the last byte): bytes -82..-1 varying
```
