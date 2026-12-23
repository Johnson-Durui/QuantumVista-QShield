# 安全说明

[English below](#security)

这是研究和教学用的代码。它没有经过安全审计，也没有防范侧信道攻击，不要用它保护真实的东西。

发现了漏洞，请不要写在公开的 issue 里，请到仓库的 [Security 页面](https://github.com/Johnson-Durui/QuantumVista-QShield/security/advisories/new)私下报告，写上版本、怎样重现、会造成什么后果。最有用的报告是：

- 算出的结果和标准不一致，或者接受了应当拒绝的签名、密文、公钥；
- C++ 代码的内存错误；
- 本机接口（`qshield serve`、`quantumvista serve`）的保护被绕过：不带令牌也能用，或者别的网站能调用；
- 私钥出现在输出、日志或报错里。

矛只能用在极小的曲线上。它不能，也不该用来碰别人的钥匙。

---

# Security

This is code for research and teaching. It has not been audited and is not hardened against side channels. Do not protect anything real with it.

Please do not report a vulnerability in a public issue. Use the repository's [Security page](https://github.com/Johnson-Durui/QuantumVista-QShield/security/advisories/new) and give the version, how to reproduce it and what it leads to. The most useful reports are:

- a result that differs from the standard, or a signature, ciphertext or public key accepted that should be refused;
- a memory error in the C++ code;
- a way around the protection of the local APIs (`qshield serve`, `quantumvista serve`): using them without the token, or from another website;
- a secret key showing up in output, logs or error messages.

The spear works on tiny curves only. It cannot be used on other people's keys, and should not be.
