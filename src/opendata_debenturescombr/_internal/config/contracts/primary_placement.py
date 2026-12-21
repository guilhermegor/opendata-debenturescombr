"""Data contracts for the three SND primary-market placement exports.

``STR_FIRST_LABEL_DESTINATION`` is four tabs: the destination header opens with the blank
cells above the fixed columns, so its first line starts with tabs, not with a label.

Pinned from the live exports of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped, so each tuple is the header the source produced, in source order.
``destinodecolocacao_e.asp`` has a two-row header; its tuple is the pinned header of the
merged row (``primary_placement_frame.merge_destination_header``), each label being the
investor-class label and the column label the export writes, joined by one space.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_COMMISSION = "Emissor"
STR_FIRST_LABEL_DESTINATION = "\t\t\t\t"
STR_FIRST_LABEL_PROGRAMS = "Programa Distribuicao"

CONTRACT_PLACEMENT_COMMISSION = FileContract(
    "SND placement and commission",
    "snd_placement_commission",
    (
        "Emissor",
        "Código do Ativo",
        "Coordenador Líder",
        "Data de Registro CVM",
        "% Coordenador",
        "% Garantia",
        "% Colocação",
        "% Outros",
        "% Total de Comissão",
        "% Regime de Colocação Firme",
        "% Regime de Colocação Melhores Esforços",
        "Moeda Emissão",
        "Volume em Moeda da Emissão",
        "Volume em US$",
        "Situação",
    ),
    (),
)

CONTRACT_PLACEMENT_DESTINATION = FileContract(
    "SND destination of placement",
    "snd_placement_destination",
    (
        "Ativo",
        "Emissor",
        "Ofício CVM/Data",
        "Valor Nominal na Data de Emissão",
        "Quantidade Emitida",
        "Quantidade Artigo 14º:",
        "Quantidade Artigo 24º:",
        "Quantidade Subscrita",
        "Quantidade Subscrita por Período de Prioridade",
        "Quantidade Subscrita por Período de Preferência",
        "Quantidade Cancelada",
        "Preço de Subscrição",
        "Taxa de Ágio",
        "Taxa de Deságio",
        "Taxa de BookBuilding",
        "Data do Início de Distribuição",
        "Data Limite de Encerramento",
        "Data do Encerramento de Distribuição",
        "Ofício CVM de Prorrogação/Data",
        "Data da Publicação do Anúncio de Início",
        "Data da Publicação do Anúncio de Encerramento",
        "Pessoas Físicas/Público em Geral: Quantidade de Subscritores",
        "Pessoas Físicas/Público em Geral: Quantidade Subscrita",
        (
            "Clubes de Investimento:/Instituições Financeiras ou Assemelhados: Quantidade de "
            "Subscritores"
        ),
        "Clubes de Investimento:/Instituições Financeiras ou Assemelhados: Quantidade Subscrita",
        "Fundos de Investimento/Fundos de Investimentos: Quantidade de Subscritores",
        "Fundos de Investimento/Fundos de Investimentos: Quantidade Subscrita",
        "Entidades de Previdência Privada:/Fundos Mútuos: Quantidade de Subscritores",
        "Entidades de Previdência Privada:/Fundos Mútuos: Quantidade Subscrita",
        "Companhias Seguradoras/Fundos de Pensão: Quantidade de Subscritores",
        "Companhias Seguradoras/Fundos de Pensão: Quantidade Subscrita",
        "Investidores Estrangeiros/Instituições Ligadas a Empresas: Quantidade de Subscritores",
        "Investidores Estrangeiros/Instituições Ligadas a Empresas: Quantidade Subscrita",
        (
            "Instituições Int. Part. Consórcio de Distrib./Dir, Cons e Emp da Informante ou "
            "Contratada: Quantidade de Subscritores"
        ),
        (
            "Instituições Int. Part. Consórcio de Distrib./Dir, Cons e Emp da Informante ou "
            "Contratada: Quantidade Subscrita"
        ),
        "Instituições Fin. Ligadas à Emissora/Clubes de Investimento: Quantidade de Subscritores",
        "Instituições Fin. Ligadas à Emissora/Clubes de Investimento: Quantidade Subscrita",
        "Demais Instituições Financeiras/Seguradoras: Quantidade de Subscritores",
        "Demais Instituições Financeiras/Seguradoras: Quantidade Subscrita",
        (
            "Demais P. Jurídicas Ligadas à Emissora ou Consórcio:/Subsidiárias do BNDES: "
            "Quantidade de Subscritores"
        ),
        (
            "Demais P. Jurídicas Ligadas à Emissora ou Consórcio:/Subsidiárias do BNDES: "
            "Quantidade Subscrita"
        ),
        "Demais Pessoas Jurídicas/PIS-Pasep: Quantidade de Subscritores",
        "Demais Pessoas Jurídicas/PIS-Pasep: Quantidade Subscrita",
        (
            "Sócios, Adm, Emp, Prep. e demais P. Lig. à emissora/Pessoas Jurídicas "
            "Não-Financeiras: Quantidade de Subscritores"
        ),
        (
            "Sócios, Adm, Emp, Prep. e demais P. Lig. à emissora/Pessoas Jurídicas "
            "Não-Financeiras: Quantidade Subscrita"
        ),
        "Outros Quantidade de Subscritores",
        "Outros Quantidade Subscrita",
        "Total Quantidade de Subscritores",
        "Total Quantidade Subscrita",
        "Observação:",
    ),
    (),
)

CONTRACT_DISTRIBUTION_PROGRAMS = FileContract(
    "SND distribution programs",
    "snd_distribution_programs",
    (
        "Programa Distribuicao",
        "Emissor",
        "Coordenador",
        "Volume Total",
    ),
    (),
)
