# **Exemplos**

Trechos autocontidos e orientados a tarefas para os usos mais comuns desta biblioteca. Cada
receita é independente — copie e ajuste.

> **Veja também:** [Uso](usage.md) para o básico · [Referência da API](api/index.md) para cada
> símbolo público.

---

## Receita: ler o cadastro de debêntures

Lê a exportação de características do SND e devolve um `DataFrame` tipado.

```python
from opendata_debenturescombr import read_characteristics


df_characteristics = read_characteristics()
```
