# KanbeAPI

Guia de uso da pasta .kanbe para integração entre projetos e agentes de IA na automação de tarefas do Kanbe. Com essa integração configurada, basta informar ao agente o que precisa ser feito: ele poderá operar a API do Kanbe para criar, atualizar, mover e organizar tarefas de forma autônoma, sem exigir escrita manual de código no dia a dia.

## Sobre o Kanbe

Kanbe é uma plataforma de gestão de tarefas e fluxo de trabalho (boards, colunas, tarefas e subtarefas), disponível em [https://kanbe.tech/](https://kanbe.tech/).

A documentação oficial da API pode ser consultada em [https://kanbe.tech/api-docs](https://kanbe.tech/api-docs).

## Finalidade desta documentação

Este documento descreve um fluxo operacional mínimo, padronizado e reutilizável para:

1. configurar a integração com a API do Kanbe em um projeto;
2. orientar a geração de tarefas por agentes de IA;
3. publicar tarefas de forma segura e repetível via scripts Python.

## Estrutura esperada

Após copiar a pasta .kanbe para o projeto, a estrutura mínima deve ser:

```text
meu_projeto/
  .kanbe/
    kanbe_api_config.yml
    kanbe_api_probe.py
    kanbe_api_upsert_tasks.py
    tasks_to_push_example.json
  src/
  README.md
```

## Fluxo mínimo recomendado

### 1) Copiar a pasta .kanbe para o projeto

A pasta .kanbe deve ficar na raiz do projeto que receberá automações de tarefas.

### 2) Ignorar .kanbe no versionamento (quando aplicável)

Em projetos versionados no GitHub ou ambientes compartilhados, recomenda-se adicionar a regra abaixo no .gitignore:

```gitignore
.kanbe/
```

Isso reduz o risco de versionar dados sensíveis e artefatos operacionais locais.

### 3) Configurar o arquivo kanbe_api_config.yml

Campos mínimos a revisar:

1. kanbe.base_url
2. kanbe.api_base_path
3. kanbe.api_key
4. kanbe.default_board_id
5. kanbe.default_column_id (opcional)
6. task_defaults (prioridade, esforço, datas, etc.)

Boas práticas de segurança:

1. utilizar rotação frequente de API keys;
2. revogar chaves antigas periodicamente;
3. nunca versionar chaves reais no repositório.

### 4) Solicitar ao agente a preparação das tarefas

Após configurar o yml, o agente pode ser instruído a:

1. resumir entregas já realizadas;
2. listar próximos itens de implementação;
3. definir coluna de destino por tarefa;
4. gerar arquivo tasks_to_push_*.json.

Exemplo de instrução para o agente:

```text
Gerar resumo das entregas e criar tarefas de backlog com subtarefas técnicas.
```

```text
Faça um resumo das tarefas já realizadas no projeto X e suba para coluna Concluídos no kanbe (id Xyz). 
Depois, liste os próximos itens de implementação e suba para coluna A no kanbe (id Abc), criando subtarefas técnicas quando necessário. 
```

### 5) Validar conectividade com o Kanbe

Executar o probe antes de publicar tarefas ou pedir para o agente verificar:

```bash
python .kanbe/kanbe_api_probe.py
```

Validações principais:

1. autenticação com a API key;
2. acesso ao board configurado;
3. disponibilidade dos endpoints.

### 6) Publicar tarefas

Com o arquivo JSON pronto, executar:

```bash
python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push_projeto.json
```

Para simulação sem escrita na API:

```bash
python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push_projeto.json --dry-run
```

## Exemplo de arquivo de tarefas

```json
[
  {
    "title": "[AGENT] Ajustar fluxo de login",
    "column_id": 824,
    "description": "Corrigir comportamento visual e validar responsividade.",
    "subtasks": [
      "Reproduzir erro em ambiente local",
      "Aplicar correção no frontend",
      "Validar regressão"
    ]
  }
]
```

## Troubleshooting rápido

1. Erro de coluna inválida: o column_id não pertence ao board informado.
2. Erro 401/403: verificar API key, permissões e board de destino.
3. Divergência de ambiente: validar base_url e api_base_path.

## Resumo

1. copiar .kanbe para o projeto;
2. proteger .kanbe no versionamento quando necessário;
3. configurar kanbe_api_config.yml;
4. gerar tasks_to_push_*.json com apoio do agente;
5. executar probe;
6. executar upsert.

## Documentação API

No arquivo `kanbe_api_agent_guide.md` dentro da pasta `.kanbe`, há um guia detalhado para agentes de IA operarem a API do Kanbe, incluindo exemplos de chamadas cURL e orientações para criação e atualização de tarefas.
