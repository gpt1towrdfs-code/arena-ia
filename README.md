# arena-ia — Workspace principal

Workspace principal do João Vitor (`joaovitormelo` / `gpt1towrdfs-code`).
Este repositório é a **fonte da verdade** do meu espaço de trabalho: tudo o que eu criar,
anotar ou codar aqui fica versionado e continua disponível nas próximas conversas.

## Estrutura

```
.
├── README.md          ← este arquivo (visão geral e convenções)
├── notas/             ← anotações, ideias, rascunhos, decisões
├── projetos/          ← código e projetos em andamento
├── scripts/           ← utilitários e automações soltas
└── .gitignore         ← já configurado (credenciais, builds, caches)
```

Novas pastas entram conforme a necessidade — se fizer sentido, crie e documente aqui.

## Convenções de commit

Mensagens curtas, em português, no imperativo:

- `Adiciona <coisa>`
- `Atualiza <coisa>`
- `Corrige <coisa>`
- `Remove <coisa>`

## Segurança

- **Nunca** commitar tokens, chaves, `.env` ou credenciais.
- O `.gitignore` já bloqueia `.env`, `*.pfx`, `secrets.json`, `.git-credentials` etc.
- Tokens de acesso devem ser rotacionados se aparecerem em texto plano em algum chat ou arquivo.

## Ambiente de execução

- Sandbox Linux (bash, Python 3, Node, git disponíveis).
- Servidores rodam em `0.0.0.0` com preview ao vivo na interface.
- O workspace é persistido entre mensagens; dependências instaladas (`node_modules`, `.venv`) não.
