# Changelog

Todas as mudanças notáveis neste projeto são documentadas neste arquivo, seguindo o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o [Semantic Versioning](https://semver.org/lang/pt-BR/).

Este arquivo é atualizado automaticamente pela esteira `scripts/auto_commit.py`.

## [Não Lançado]

## [0.6.0] - 2026-12-03

### Adicionado
- **voice**: agente de voz continuo maos livres com controle total do app — *Permitir operar todo o aplicativo apenas conversando por voz em loop continuo com confirmacao falada de seguranca e atalho rapido fora do app sem drenar bateria.*


## [0.5.0] - 2026-12-03

### Adicionado
- **perf**: otimizar orquestrador single-pass, SSE streaming, cache e sqlite — *Reduzir drasticamente a latencia do agente no Ollama local e deixar o app mais fluido inclusive no Moto E7, mantendo SQLite FTS5 no caminho quente e arquivamento frio opcional em Parquet.*


## [0.4.1] - 2026-12-03

### Adicionado
- **updates**: adicionar checagem automatica de atualizacoes no app e servidor — *Permitir que o app Android e o servidor PC/WSL2 detectem novas versoes no GitHub Releases automaticamente e baixem o APK exato do aparelho.*


## [0.4.0] - 2026-12-03

### Adicionado
- **system**: paleta suave 5 cores, prompt evolutivo FTS5 e auditoria de seguranca — *Atender preferencias visuais suaves de cores, evoluir o system prompt com memoria indexada FTS5 e monitorar tentativas de invasao e requisicoes no backend.*


## [0.3.0] - 2026-12-03

### Adicionado
- **copilot**: adicionar orquestrador ReAct, debitos estimados amarelos e graficos — *Permitir gerenciar financas conversando com o assistente via ferramentas ReAct, registrar debitos estimados em amarelo com aprovacao humana e visualizar graficos detalhados.*


## [0.2.3] - 2026-12-03


### Adicionado
- **docker**: empacotar servidor e Ollama com Docker Compose e Nginx — *Permitir subir todo o backend e o Ollama com um unico comando docker compose no PC ou na VPS Hostinger com Nginx.*
- **docker**: adicionar modo leve WSL2 sem Docker Desktop e sem duplicar Ollama — *Permitir rodar o monitor-backend diretamente no Docker Engine nativo do Ubuntu WSL2 com volume ext4 para SQLite e reaproveitando o Ollama do Windows sem pesar na RAM.*
### Corrigido
- **test**: rolar ListView no teste do assistente de permissoes — *Corrigir falha do flutter test no GitHub Actions causada por itens fora da viewport padrao 800x600 no ListView.*
- **docker**: usar network_mode host no WSL2 mirrored para conectar ao Ollama — *Permitir que o container monitor-backend no WSL2 com networkingMode=mirrored alcance o Ollama do Windows em 127.0.0.1:11434 e atenda na porta 8765 do Wi-Fi.*


## [0.2.2] - 2026-12-03

### Adicionado
- **mobile**: pedir permissoes na primeira abertura e auto-sincronizar webhook — *Permitir liberar microfone, notificacoes (WhatsApp e Nubank) e segundo plano logo na primeira abertura do app e eliminar a copia manual do WEBHOOK_TOKEN nos celulares.*


## [0.2.1] - 2026-12-02



### Adicionado
- **backend**: suportar Gemini 3.8 Flash e subdominio monitor.viaamoris.com.br — *Atender o modelo gemini-3.8-flash com header x-goog-api-key, resiliencia contra 503 e preservar o site atual em viaamoris.com.br*
### Documentação
- **guias**: adicionar guia completo de configuracao das variaveis de ambiente — *Orientar passo a passo como preencher PINs, chaves, Gemini, Ollama, IMAP e webhook no backend/.env*
### Corrigido
- **ci**: gerar local.properties antes do gradle wrapper no build APK — *Corrigir falha do Gradle ao avaliar settings.gradle sem local.properties no runner Ubuntu*


## [0.2.0] - 2026-12-02


### Documentação
- **guias**: documentar modo casal, captura automatica Nubank, voz e biometria — *Facilitar configuracao dos celulares Samsung, Redmi e Moto E7 para Adriel e Ludmylla*
### Adicionado
- **backend**: adicionar perfis Adriel e Ludmylla, modo casal/separado e onboarding — *Permitir uso conjunto ou individual pelo Adriel e pela Ludmylla Teixeira com senha propria e perfil vivo*
- **backend**: adicionar leitor Nubank/bancos, sonhos e dashboards por periodo — *Contabilizar automaticamente notificacoes bancarias e oferecer historico diario/semanal/mensal com sonhos e check-ins*
- **backend**: implementar agente de voz, navegacao por comando e testes v0.2 — *Permitir controle do app por voz, lancamentos falados, transcricao opcional e cobertura de testes do modo casal e Nubank*
- **flutter**: adicionar modo casal, leitor Nubank, dashboards, voz e biometria — *Permitir uso por Adriel e Ludmylla com onboarding, leitor Nubank nativo, visao diaria/semanal/mensal, voz STT/TTS e biometria*


## [0.1.0] - 2026-12-02





### Infraestrutura e CI
- **deploy**: adicionar esteira GitHub Actions para APK, deploy VPS Hostinger e guias — *Permitir build automatico dos APKs Moto E7 e Redmi na nuvem, acesso remoto seguro fora de casa e documentacao completa de uso*
### Testes
- **backend**: adicionar suite automatizada de importadores, agentes e API — *Garantir confiabilidade de ingestao WhatsApp, importacao CSV/XLSX/OFX, calculo de score e roteamento IA*
### Adicionado
- **backend**: estruturar nucleo FastAPI, SQLite WAL e autenticacao dupla — *Criar base segura e leve em Python 3.11 com persistencia SQLite e suporte simultaneo a Bearer Token (Flutter) e Cookie*
- **backend**: adicionar roteador de IA hibrida e servicos IMAP, CSV/XLSX/OFX e RSS — *Conectar provedores Ollama e Gemini com privacidade e suportar leitura de emails, planilhas/extratos e feeds*
- **backend**: implementar 6 agentes, orquestrador IA e API REST completa — *Orquestrar triagem de emails, WhatsApp, saude financeira, agenda e interesses com endpoints seguros para o app Flutter*
- **flutter**: criar aplicativo Android completo com leitor nativo de WhatsApp — *Entregar interface mobile usual do Moto E7 ao Redmi com captura direta de notificacoes sem depender de MacroDroid*
### Manutenção e Governança
- **governanca**: inicializar padrao de versionamento, documentacao e esteira de commits — *Estabelecer regras claras de SemVer, ADRs, historico rastreavel e automacao de commits antes de escrever codigo*
### Documentação
- Estrutura inicial de governança, versionamento, templates de documentação e ADRs (`governanca`).
