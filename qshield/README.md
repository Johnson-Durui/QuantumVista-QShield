[English](README.en.md) · [回到矛与盾](../README.md)

# QShield

从零手写的抗量子密码库：ML-KEM（FIPS 203）、ML-DSA（FIPS 204）、SLH-DSA（FIPS 205），用 C++20 写成，不依赖任何密码库，Python 可以直接调用。

它是研究代码，没有经过安全审计，也没有防范侧信道攻击。不要用它保护真实的东西。

## 安装

```bash
pip install ./qshield
qshield doctor
```

在仓库的根目录运行，需要 Python 3.10 以上和一个 C++20 编译器。`qshield doctor` 用一百来道官方考题检查装好的库，几秒钟就有结果。

## 命令行

给文件签名，改一个词，签名就作废：

```console
$ qshield keygen --label me
Passphrase:
Repeat it:
ML-DSA-65 key "me", id 55213efee08110b5
public key 1952 bytes, fingerprint 050f6467a7e2f7455be070946a217884
$ qshield sign note.txt --key me
Passphrase:
wrote note.txt.sig (3309 bytes)
$ qshield verify note.txt --key me --signature note.txt.sig
valid
# now change one word in note.txt
$ qshield verify note.txt --key me --signature note.txt.sig
INVALID
```

私钥用你输入的口令加密后存在 `~/.qshield`，口令只用来推导密钥，不保存。

| 命令 | 做什么 |
|---|---|
| `qshield conformance` | 跑随包附带的官方考题，列出每种算法的结果 |
| `qshield keygen` / `keys` | 新建、列出密钥 |
| `qshield sign` / `verify` | 给文件签名、验证签名 |
| `qshield encrypt` / `decrypt` | 加密、解密文件（X25519 和 ML-KEM-768 一起用，格式是本项目自己定的） |
| `qshield scan 路径` | 在源代码里找量子计算机能破解的算法 |
| `qshield address 地址` | 说明一个比特币地址暴露了什么 |
| `qshield p2mr 文件.json` | 按 BIP-360 草案生成 P2MR 地址 |
| `qshield serve` | 在本机提供同样功能的 HTTP 接口，需要 `pip install "./qshield[server]"` |

退出码：0 表示做完了；1 表示答案是“否”，比如签名无效、文件被改过、扫描有发现；2 表示没能做成，原因写在 `error:` 后面。

## 在 Python 里用

```python
from qshield import crypto

ek, dk = crypto.mlkem_keygen(768)            # 公钥、私钥
ciphertext, key = crypto.mlkem_encaps(768, ek)
assert crypto.mlkem_decaps(768, dk, ciphertext) == key

pk, sk = crypto.mldsa_keygen(65)
signature = crypto.mldsa_sign(65, sk, b"hello")
assert crypto.mldsa_verify(65, pk, b"hello", signature)
assert not crypto.mldsa_verify(65, pk, b"hellp", signature)
```

长度不对的输入会报错。找不到 C++ 库时，每个函数都报错，不会换成别的实现。

## 里面有什么

| 算法 | 标准 | 实现 |
|---|---|---|
| ML-KEM-512 / 768 / 1024 | FIPS 203 | [ml_kem_fips203.cpp](cpp_core/ml_kem_fips203.cpp) |
| ML-DSA-44 / 65 / 87，含上下文、预哈希、外部 μ | FIPS 204 | [ml_dsa_fips204.cpp](cpp_core/ml_dsa_fips204.cpp) |
| SLH-DSA，十二个参数集 | FIPS 205 | [slh_dsa_fips205.cpp](cpp_core/slh_dsa_fips205.cpp) |
| SHA-3、SHAKE、AES-256-GCM、X25519 | FIPS 202、SP 800-38D、RFC 7748 | [keccak_and_aes_gcm.cpp](cpp_core/keccak_and_aes_gcm.cpp) 等 |
| SHA-2、HMAC | FIPS 180-4、FIPS 198-1 | [sha2_and_hash_api.cpp](cpp_core/sha2_and_hash_api.cpp) |
| secp256k1 的 ECDSA 和施诺尔签名，Taproot，P2MR | BIP-340、BIP-341、BIP-360 草案 | [bitcoin_secp256k1.cpp](cpp_core/bitcoin_secp256k1.cpp) |

每种算法过了多少道官方考题，见[验证记录](../docs/VERIFICATION.md)。

## 要知道的几件事

- 扫描器认得测试里全部 30 个样例，也不误报那几行无害的代码。规则就是照着这些样例写的，换成你的代码，它会有漏掉的，也会有认错的。
- `encrypt` 用的文件格式 QSENV1 是本项目自己定的，别的软件打不开。
- `qshield.bitcoin.dualsig` 把一个施诺尔签名和一个 ML-DSA 签名绑在一起，是个实验，不是比特币的提案。BIP-360 只定义了 P2MR 输出，不含任何抗量子签名。
- HTTP 接口默认只听 127.0.0.1，每次启动换一个令牌，拒绝别的网站发来的请求。
