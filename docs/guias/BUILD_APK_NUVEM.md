# Guia de Compilação do APK na Nuvem (GitHub Actions)

Para manter seu PC leve (sem instalar Android Studio ou gigabytes de SDK), o aplicativo Flutter é compilado automaticamente na nuvem pelo workflow [build-android.yml](../../.github/workflows/build-android.yml).

---

## 1. Como Gerar os APKs pela Primeira Vez

1. Crie um repositório privado no GitHub (ex.: `monitor-pessoal`).
2. No diretório `C:\meus projetos\monitor-pessoal`, vincule e envie a branch `main`:
   ```powershell
   git remote add origin https://github.com/<SEU_USUARIO>/monitor-pessoal.git
   git push -u origin main
   ```
3. Acesse a aba **Actions** no GitHub e acompanhe o workflow **Build Android APK (Moto E7 + Redmi)** (ou clique em *Run workflow*).
4. Ao concluir (~3–5 minutos), baixe o pacote **`monitor-pessoal-apks`** na seção *Artifacts*.

---

## 2. Qual APK Instalar em Cada Celular?

Dentro do `.zip` baixado vêm 3 arquivos:

| Arquivo APK | Celular Recomendado | Motivo |
| :--- | :--- | :--- |
| `monitor-pessoal-moto-e7-armeabi-v7a.apk` | **Moto E7** (Android 10, 32-bit/ARMv7) | Binário menor e otimizado para RAM reduzida |
| `monitor-pessoal-redmi-arm64-v8a.apk` | **Redmi** e aparelhos 64-bit modernos | Máximo desempenho em processadores ARM64 |
| `monitor-pessoal-universal.apk` | Qualquer Android 7.0+ | Funciona em todos os aparelhos |

---

## 3. Publicando Novas Versões (Releases)

Ao usar a esteira com `--bump` e `--tag`:
```powershell
.\scripts\auto-commit.ps1 -Type feat -Scope flutter -Summary "melhorar tela inicial" -Why "Facilitar leitura rapida" -How "Ajustado layout dos cards" -Bump minor -Tag -Push
```
O GitHub Actions cria automaticamente uma **Release** com os 3 APKs anexados para você baixar direto pelo celular!
