import io
import unicodedata
import pandas as pd
from django.http import HttpResponse
from django.shortcuts import render

# Lista oficial de CUEs Anexos correspondientes a Escuelas Técnicas de Nivel Secundario
CUES_TECNICAS = {
    '220015600', '220026200', '220028800', '220055300', '220056800',
    '220084300', '220089100', '220089700', '220090800', '220097400',
    '220099300', '220103300', '220103400', '220103600', '220108800',
    '220114300', '220115800', '220117900', '220123600', '220126900',
    '220130800', '220136600', '220136700', '220141100', '220144200',
    '220149100', '220189900', '220191000', '220198300', '220203300',
    '220203700', '220211500', '220223800', '220230600', '220236200',
    '220241100', '220241400', '220242000', '220262000', '220262100',
    '220280400', '220282700'
}

# Orden institucional estricto de las Regiones y Subregiones Educativas
ORDEN_REGIONES = [
    'R.E. 1', 'SUB. R.E. 1-A', 'SUB. R.E. 1-B',
    'R.E. 2', 'SUB. R.E. 2-A', 'SUB. R.E. 2-B',
    'R.E. 3', 'SUB. R.E. 3',
    'R.E. 4-A', 'R.E. 4-B',
    'R.E. 5', 'SUB. R.E. 5',
    'R.E. 6', 'R.E. 7',
    'R.E. 8-A', 'R.E. 8-B',
    'R.E. 9',
    'R.E. 10-A', 'R.E. 10-B', 'R.E. 10-C'
]

def _filtrar_secundario_comun(df_resultado):
    """
    Conserva únicamente las filas cuyo valor en la columna 'nivel'
    corresponda exactamente a 'Secundario - Común' (excluyendo
    'Secundario - Adultos', 'Inicial - Común', 'Primario - Común',
    'Primario - Adultos', etc.).
    """
    cols_nivel = [col for col in df_resultado.columns if 'nivel' in col.lower().strip()]
    if not cols_nivel:
        return df_resultado.iloc[0:0].copy()

    def _limpiar(val):
        if pd.isna(val):
            return ""
        texto = str(val).strip().lower()
        texto = unicodedata.normalize("NFKD", texto)
        texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
        # Normaliza espacios alrededor del guion: "secundario-comun" -> "secundario - comun"
        partes = [p.strip() for p in texto.split("-")]
        return " - ".join(partes)

    mascara_total = pd.Series(False, index=df_resultado.index)
    for col in cols_nivel:
        limpio = df_resultado[col].apply(_limpiar)
        mascara_total = mascara_total | limpio.isin(["secundario - comun", "secundario - comn"])

    return df_resultado[mascara_total].copy()


def _ordenar_columnas_prefijo_tipo(df_pivot, prefijos_ordenados):
    """
    Ordena columnas con formato '<Prefijo> - <Tipo>' asegurando que 'Cabecera'
    vaya antes que 'Anexo' y que no falten columnas (rellenando con 0 si no hay datos).
    """
    if df_pivot.empty and len(df_pivot.columns) == 0:
        df_pivot = pd.DataFrame(index=df_pivot.index)

    columnas_finales = []
    for prefijo in prefijos_ordenados:
        for tipo in ['Cabecera', 'Anexo']:
            nombre_col = f"{prefijo} - {tipo}"
            if nombre_col not in df_pivot.columns:
                df_pivot[nombre_col] = 0
            columnas_finales.append(nombre_col)
    return df_pivot[columnas_finales]


def generar_reporte_sec_tec_bach_por_ambito(df_resultado, contar_establecimientos=False):
    """
    Genera el reporte de Técnicas y Bachilleres discriminado por Ámbito (Urbano / Rural)
    y Tipo (Cabecera / Anexo) únicamente para 'Secundario - Común'.
    """
    col_regional = None
    col_cue_anexo = None
    col_ambito = None
    col_estado = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_ambito and ('ambito' in col_lower or 'ámbito' in col_lower):
            col_ambito = col
        elif not col_estado and ('estado' in col_lower and 'inscrip' in col_lower):
            col_estado = col

    col_regional_salida = col_regional or 'Regional'

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({"Estado": ["No se pudo generar el reporte Secundario Tec/Bach por ámbito."]})

    df_trabajo = _filtrar_secundario_comun(df_resultado)

    if not contar_establecimientos and col_estado:
        df_trabajo = df_trabajo[df_trabajo[col_estado].astype(str).str.strip().str.lower() == 'regular'].copy()

    columnas_finales = [
        'Técnica - Urbano - Cabecera', 'Técnica - Urbano - Anexo',
        'Técnica - Rural - Cabecera', 'Técnica - Rural - Anexo',
        'Bachiller - Urbano - Cabecera', 'Bachiller - Urbano - Anexo',
        'Bachiller - Rural - Cabecera', 'Bachiller - Rural - Anexo'
    ]

    if df_trabajo.empty:
        pivot_vacio = pd.DataFrame(0, index=ORDEN_REGIONES, columns=columnas_finales)
        pivot_vacio.loc['Total general'] = 0
        return pivot_vacio.reset_index().rename(columns={'index': col_regional_salida})

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )
    df_trabajo['modalidad_tec'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Técnica' if x in CUES_TECNICAS else 'Bachiller'
    )

    if col_ambito:
        df_trabajo['tipo_ambito'] = (
            df_trabajo[col_ambito]
            .astype(str)
            .str.strip()
            .str.lower()
            .apply(lambda x: 'Urbano' if 'urbano' in x else 'Rural')
        )
    else:
        df_trabajo['tipo_ambito'] = 'Urbano'

    df_trabajo['grupo_col'] = (
        df_trabajo['modalidad_tec'] + ' - ' + df_trabajo['tipo_ambito'] + ' - ' + df_trabajo['tipo_cue']
    )

    if contar_establecimientos:
        df_base = (
            df_trabajo.dropna(subset=[col_regional])
            .drop_duplicates(subset=['cue_anexo_str'])
        )
        agg = 'count'
    else:
        df_base = df_trabajo
        agg = 'size'

    if df_base.empty:
        pivot_vacio = pd.DataFrame(0, index=ORDEN_REGIONES, columns=columnas_finales)
        pivot_vacio.loc['Total general'] = 0
        return pivot_vacio.reset_index().rename(columns={'index': col_regional_salida})

    pivot = pd.pivot_table(
        df_base,
        index=col_regional,
        columns='grupo_col',
        values='cue_anexo_str',
        aggfunc=agg,
        fill_value=0
    )

    prefijos = [
        'Técnica - Urbano', 'Técnica - Rural',
        'Bachiller - Urbano', 'Bachiller - Rural'
    ]
    pivot = _ordenar_columnas_prefijo_tipo(pivot, prefijos)
    pivot = pivot.reindex(ORDEN_REGIONES, fill_value=0)
    pivot.loc['Total general'] = pivot.sum(axis=0)
    return pivot.reset_index().rename(columns={'index': col_regional_salida})


def generar_reporte_sec_tec_bach_por_sector(df_resultado, contar_establecimientos=False):
    """
    Genera el reporte de Técnicas y Bachilleres discriminado por Sector
    (Estatal, Privado, Gestión Social/Cooperativa, etc.) y Tipo (Cabecera / Anexo)
    únicamente para 'Secundario - Común'.
    """
    col_regional = None
    col_cue_anexo = None
    col_sector = None
    col_estado = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_sector and 'sector' in col_lower:
            col_sector = col
        elif not col_estado and ('estado' in col_lower and 'inscrip' in col_lower):
            col_estado = col

    col_regional_salida = col_regional or 'Regional'

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({"Estado": ["No se pudo generar el reporte Secundario Tec/Bach por sector."]})

    df_trabajo = _filtrar_secundario_comun(df_resultado)

    if not contar_establecimientos and col_estado:
        df_trabajo = df_trabajo[df_trabajo[col_estado].astype(str).str.strip().str.lower() == 'regular'].copy()

    if df_trabajo.empty:
        sectores_base = ['Estatal', 'Privado', 'Gestión Social']
        if col_sector:
            detectados = sorted(
                list(set(df_resultado[col_sector].dropna().astype(str).str.strip().str.title()))
            )
            if detectados:
                sectores_base = detectados

        columnas_vacias = []
        for modalidad in ['Técnica', 'Bachiller']:
            for sector in sectores_base:
                for tipo in ['Cabecera', 'Anexo']:
                    columnas_vacias.append(f"{modalidad} - {sector} - {tipo}")

        pivot_vacio = pd.DataFrame(0, index=ORDEN_REGIONES, columns=columnas_vacias)
        pivot_vacio.loc['Total general'] = 0
        return pivot_vacio.reset_index().rename(columns={'index': col_regional_salida})

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )
    df_trabajo['modalidad_tec'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Técnica' if x in CUES_TECNICAS else 'Bachiller'
    )

    if col_sector:
        df_trabajo['sector_limpio'] = df_trabajo[col_sector].astype(str).str.strip().str.title()
    else:
        df_trabajo['sector_limpio'] = 'No especificado'

    df_trabajo['grupo_col'] = (
        df_trabajo['modalidad_tec'] + ' - ' + df_trabajo['sector_limpio'] + ' - ' + df_trabajo['tipo_cue']
    )

    if contar_establecimientos:
        df_base = (
            df_trabajo.dropna(subset=[col_regional])
            .drop_duplicates(subset=['cue_anexo_str'])
        )
        agg = 'count'
    else:
        df_base = df_trabajo
        agg = 'size'

    if df_base.empty:
        pivot_vacio = pd.DataFrame(0, index=ORDEN_REGIONES, columns=[
            'Técnica - Estatal - Cabecera', 'Técnica - Estatal - Anexo',
            'Bachiller - Estatal - Cabecera', 'Bachiller - Estatal - Anexo'
        ])
        pivot_vacio.loc['Total general'] = 0
        return pivot_vacio.reset_index().rename(columns={'index': col_regional_salida})

    pivot = pd.pivot_table(
        df_base,
        index=col_regional,
        columns='grupo_col',
        values='cue_anexo_str',
        aggfunc=agg,
        fill_value=0
    )

    sectores_detectados = sorted(
        list(set(col.split(' - ')[1] for col in pivot.columns if len(col.split(' - ')) == 3))
    )
    prefijos = []
    for modalidad in ['Técnica', 'Bachiller']:
        for sector in sectores_detectados:
            prefijos.append(f"{modalidad} - {sector}")

    pivot = _ordenar_columnas_prefijo_tipo(pivot, prefijos)
    pivot = pivot.reindex(ORDEN_REGIONES, fill_value=0)
    pivot.loc['Total general'] = pivot.sum(axis=0)
    return pivot.reset_index().rename(columns={'index': col_regional_salida})

def _ordenar_columnas_sector(df_pivot):
    """
    Ordena las columnas de sector para que aparezca siempre 'Cabecera' antes que 'Anexo'
    dentro de cada sector (ej. Estatal - Cabecera, Estatal - Anexo, Privado - Cabecera...).
    """
    sectores = sorted(list(set(col.split(' - ')[0] for col in df_pivot.columns if ' - ' in col)))
    columnas_ordenadas = []
    for sector in sectores:
        for tipo in ['Cabecera', 'Anexo']:
            col_nombre = f"{sector} - {tipo}"
            if col_nombre not in df_pivot.columns:
                df_pivot[col_nombre] = 0
            columnas_ordenadas.append(col_nombre)
    return df_pivot[columnas_ordenadas]


def generar_tabla_dinamica_region(df_resultado):
    """
    Filtra solo los registros con estado 'Regular', ordena estrictamente las regiones
    y genera una tabla dinámica agrupando por región educativa y año/sala.
    """
    col_regional = None
    col_anio = None
    col_estado = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        if not col_anio and any(term in col_lower for term in ['ao', 'año', 'anio', 'ano', 'grado', 'sala']):
            col_anio = col
        if not col_estado and ('estado' in col_lower and 'inscrip' in col_lower):
            col_estado = col

    if not col_regional or not col_anio:
        return pd.DataFrame({
            "Estado": ["No se pudo generar la tabla dinámica automáticamente."],
            "Detalle": [f"Regional encontrada: {col_regional}, Año/Sala encontrada: {col_anio}"],
            "Columnas_en_archivo": [", ".join(list(df_resultado.columns))]
        })

    if col_estado:
        df_filtrado = df_resultado[df_resultado[col_estado].astype(str).str.strip().str.lower() == 'regular'].copy()
    else:
        df_filtrado = df_resultado.copy()

    pivot = pd.pivot_table(
        df_filtrado,
        index=col_regional,
        columns=col_anio,
        aggfunc='size',
        fill_value=0
    )

    pivot = pivot.reindex(ORDEN_REGIONES, fill_value=0)
    pivot.loc['Total general'] = pivot.sum(axis=0)
    pivot = pivot.reset_index()

    return pivot


def generar_reporte_establecimientos(df_resultado):
    """
    Genera un reporte de establecimientos únicos (cue_anexo) agrupados por Regional,
    clasificados por Ámbito (Urbano / Rural) y Tipo (Cabecera / Anexo), sin MultiIndex.
    """
    col_regional = None
    col_cue_anexo = None
    col_ambito = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_ambito and 'ambito' in col_lower:
            col_ambito = col

    if not col_ambito:
        for col in df_resultado.columns:
            if 'ámbito' in col.lower() or 'ambito' in col.lower():
                col_ambito = col
                break

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({
            "Estado": ["No se pudo generar el reporte de establecimientos."],
            "Detalle": [f"Regional encontrada: {col_regional}, CUE Anexo encontrado: {col_cue_anexo}"]
        })

    df_trabajo = df_resultado.copy()

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )

    if col_ambito:
        df_trabajo['ambito_limpio'] = df_trabajo[col_ambito].astype(str).str.strip().str.lower()
        df_trabajo['tipo_ambito'] = df_trabajo['ambito_limpio'].apply(
            lambda x: 'Urbano' if 'urbano' in x else 'Rural'
        )
    else:
        df_trabajo['tipo_ambito'] = 'Urbano'

    # Columna plana para evitar MultiIndex al exportar a Excel
    df_trabajo['ambito_tipo_col'] = df_trabajo['tipo_ambito'] + ' - ' + df_trabajo['tipo_cue']

    df_unicos = df_trabajo[[col_regional, 'cue_anexo_str', 'ambito_tipo_col']].drop_duplicates(subset=['cue_anexo_str'])

    pivot = pd.pivot_table(
        df_unicos,
        index=col_regional,
        columns='ambito_tipo_col',
        values='cue_anexo_str',
        aggfunc='count',
        fill_value=0
    )

    columnas_deseadas = ['Urbano - Cabecera', 'Urbano - Anexo', 'Rural - Cabecera', 'Rural - Anexo']
    for col in columnas_deseadas:
        if col not in pivot.columns:
            pivot[col] = 0
    pivot = pivot[columnas_deseadas]

    pivot = pivot.reindex(ORDEN_REGIONES, fill_value=0)
    pivot.loc['Total general'] = pivot.sum(axis=0)
    pivot = pivot.reset_index()

    return pivot


def generar_reporte_por_sector(df_resultado):
    """
    Genera un reporte de establecimientos únicos (cue_anexo) agrupados por Regional,
    clasificados por Sector y Tipo (Cabecera / Anexo), sin MultiIndex y con orden estricto.
    """
    col_regional = None
    col_cue_anexo = None
    col_sector = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_sector and 'sector' in col_lower:
            col_sector = col

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({
            "Estado": ["No se pudo generar el reporte por sector."],
            "Detalle": [f"Regional encontrada: {col_regional}, CUE Anexo encontrado: {col_cue_anexo}"]
        })

    df_trabajo = df_resultado.copy()

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )

    if col_sector:
        df_trabajo['sector_limpio'] = df_trabajo[col_sector].astype(str).str.strip().str.title()
    else:
        df_trabajo['sector_limpio'] = 'No especificado'

    # Columna plana para evitar MultiIndex
    df_trabajo['sector_tipo_col'] = df_trabajo['sector_limpio'] + ' - ' + df_trabajo['tipo_cue']

    df_unicos = df_trabajo[[col_regional, 'cue_anexo_str', 'sector_tipo_col']].drop_duplicates(subset=['cue_anexo_str'])

    pivot_sector = pd.pivot_table(
        df_unicos,
        index=col_regional,
        columns='sector_tipo_col',
        values='cue_anexo_str',
        aggfunc='count',
        fill_value=0
    )

    pivot_sector = _ordenar_columnas_sector(pivot_sector)
    pivot_sector = pivot_sector.reindex(ORDEN_REGIONES, fill_value=0)

    pivot_sector.loc['Total general'] = pivot_sector.sum(axis=0)
    pivot_sector = pivot_sector.reset_index()

    return pivot_sector


def generar_reporte_matricula_por_ambito_y_tipo(df_resultado):
    """
    Genera el reporte de matrículas regulares agrupadas por Regional,
    ordenadas explícitamente por Ámbito y Tipo, y con orden estricto de Regiones.
    """
    col_regional = None
    col_cue_anexo = None
    col_ambito = None
    col_estado = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_ambito and 'ambito' in col_lower:
            col_ambito = col
        elif not col_estado and ('estado' in col_lower and 'inscrip' in col_lower):
            col_estado = col

    if not col_ambito:
        for col in df_resultado.columns:
            if 'ámbito' in col.lower() or 'ambito' in col.lower():
                col_ambito = col
                break

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({"Estado": ["No se pudo generar el reporte de matrícula por ámbito y tipo."]})

    df_trabajo = df_resultado.copy()

    if col_estado:
        df_trabajo = df_trabajo[df_trabajo[col_estado].astype(str).str.strip().str.lower() == 'regular'].copy()

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )

    if col_ambito:
        df_trabajo['ambito_limpio'] = df_trabajo[col_ambito].astype(str).str.strip().str.lower()
        df_trabajo['tipo_ambito'] = df_trabajo['ambito_limpio'].apply(
            lambda x: 'Urbano' if 'urbano' in x else 'Rural'
        )
    else:
        df_trabajo['tipo_ambito'] = 'Urbano'

    df_trabajo['ambito_tipo_col'] = df_trabajo['tipo_ambito'] + ' - ' + df_trabajo['tipo_cue']

    pivot_mat_ambito = pd.pivot_table(
        df_trabajo,
        index=col_regional,
        columns='ambito_tipo_col',
        values='cue_anexo_str',
        aggfunc='size',
        fill_value=0
    )

    columnas_deseadas = ['Urbano - Cabecera', 'Urbano - Anexo', 'Rural - Cabecera', 'Rural - Anexo']
    for col in columnas_deseadas:
        if col not in pivot_mat_ambito.columns:
            pivot_mat_ambito[col] = 0
    pivot_mat_ambito = pivot_mat_ambito[columnas_deseadas]

    pivot_mat_ambito = pivot_mat_ambito.reindex(ORDEN_REGIONES, fill_value=0)

    pivot_mat_ambito.loc['Total general'] = pivot_mat_ambito.sum(axis=0)
    pivot_mat_ambito = pivot_mat_ambito.reset_index()

    return pivot_mat_ambito


def generar_reporte_matricula_por_sector_y_tipo(df_resultado):
    """
    Genera un reporte de matrículas regulares agrupadas por Regional,
    clasificadas por Sector y Tipo sin MultiIndex y con orden estricto de regiones.
    """
    col_regional = None
    col_cue_anexo = None
    col_sector = None
    col_estado = None

    for col in df_resultado.columns:
        col_lower = col.lower().strip()
        if not col_regional and ('regional' in col_lower or 'región' in col_lower):
            col_regional = col
        elif not col_cue_anexo and 'cue' in col_lower and 'anexo' in col_lower and 'clean' not in col_lower:
            col_cue_anexo = col
        elif not col_sector and 'sector' in col_lower:
            col_sector = col
        elif not col_estado and ('estado' in col_lower and 'inscrip' in col_lower):
            col_estado = col

    if not col_regional or not col_cue_anexo:
        return pd.DataFrame({"Estado": ["No se pudo generar el reporte de matrícula por sector y tipo."]})

    df_trabajo = df_resultado.copy()

    if col_estado:
        df_trabajo = df_trabajo[df_trabajo[col_estado].astype(str).str.strip().str.lower() == 'regular'].copy()

    df_trabajo['cue_anexo_str'] = (
        pd.to_numeric(df_trabajo[col_cue_anexo], errors='coerce')
        .fillna(0)
        .astype(int)
        .astype(str)
        .str.zfill(9)
    )

    df_trabajo['tipo_cue'] = df_trabajo['cue_anexo_str'].apply(
        lambda x: 'Cabecera' if x.endswith('00') else 'Anexo'
    )

    if col_sector:
        df_trabajo['sector_limpio'] = df_trabajo[col_sector].astype(str).str.strip().str.title()
    else:
        df_trabajo['sector_limpio'] = 'No especificado'

    df_trabajo['sector_tipo_col'] = df_trabajo['sector_limpio'] + ' - ' + df_trabajo['tipo_cue']

    pivot_mat_sector = pd.pivot_table(
        df_trabajo,
        index=col_regional,
        columns='sector_tipo_col',
        values='cue_anexo_str',
        aggfunc='size',
        fill_value=0
    )

    pivot_mat_sector = _ordenar_columnas_sector(pivot_mat_sector)
    pivot_mat_sector = pivot_mat_sector.reindex(ORDEN_REGIONES, fill_value=0)

    pivot_mat_sector.loc['Total general'] = pivot_mat_sector.sum(axis=0)
    pivot_mat_sector = pivot_mat_sector.reset_index()

    return pivot_mat_sector



def procesar_archivos(request):
    if request.method == 'POST' and request.FILES.get('archivo_sge') and request.FILES.get('archivo_padron'):
        archivo_sge = request.FILES['archivo_sge']
        archivo_padron = request.FILES['archivo_padron']

        bytes_sge = archivo_sge.read()
        bytes_padron = archivo_padron.read()

        df_sge = None
        for enc in ['utf-8', 'latin-1', 'cp1252']:
            try:
                texto_io = io.TextIOWrapper(io.BytesIO(bytes_sge), encoding=enc, errors='strict')
                df_sge = pd.read_csv(texto_io, sep=None, engine='python', dtype=str)
                break
            except Exception:
                continue

        if df_sge is None:
            try:
                df_sge = pd.read_excel(io.BytesIO(bytes_sge), dtype=str)
            except Exception as e:
                return HttpResponse(f"<h3>Error:</h3><p>No se pudo leer el archivo SGE. Detalle: {e}</p>", status=400)

        df_padron = None
        try:
            df_padron = pd.read_excel(io.BytesIO(bytes_padron), dtype=str)
        except Exception:
            for enc in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    texto_io = io.TextIOWrapper(io.BytesIO(bytes_padron), encoding=enc, errors='strict')
                    df_padron = pd.read_csv(texto_io, sep=None, engine='python', dtype=str)
                    break
                except Exception:
                    continue

        if df_padron is None:
            return HttpResponse("<h3>Error:</h3><p>No se pudo leer el archivo de Padrón en ningún formato conocido.</p>", status=400)

        df_sge.columns = df_sge.columns.astype(str).str.strip()
        df_padron.columns = df_padron.columns.astype(str).str.strip()

        col_key_sge = None
        for col in df_sge.columns:
            if col.lower().replace('_', '') in ['cueanexo', 'cueanexonum']:
                col_key_sge = col
                break

        col_key_padron = None
        col_cue_padron = None
        col_anexo_padron = None

        for col in df_padron.columns:
            col_clean = col.lower().replace('_', '')
            if col_clean in ['cueanexo', 'cueanexonum']:
                col_key_padron = col
            elif col_clean in ['cue', 'cue-num']:
                col_cue_padron = col
            elif col_clean in ['anexo', 'anexonum']:
                col_anexo_padron = col

        if not col_key_sge:
            return HttpResponse(
                f"<h3>Error:</h3><p>No se encontró la columna de CUE Anexo en SGE. Columnas detectadas: {list(df_sge.columns)}</p>",
                status=400
            )

        if col_key_padron:
            df_padron['cue_anexo_clean'] = (
                pd.to_numeric(df_padron[col_key_padron], errors='coerce')
                .fillna(0)
                .astype(int)
                .astype(str)
                .str.zfill(9)
            )
        elif col_cue_padron and col_anexo_padron:
            cue_num = pd.to_numeric(df_padron[col_cue_padron], errors='coerce').fillna(0)
            anexo_num = pd.to_numeric(df_padron[col_anexo_padron], errors='coerce').fillna(0)
            df_padron['cue_anexo_clean'] = (
                (cue_num * 100 + anexo_num)
                .astype(int)
                .astype(str)
                .str.zfill(9)
            )
        else:
            return HttpResponse(
                f"<h3>Error:</h3><p>No se encontraron las columnas clave en Padrón. Columnas detectadas: {list(df_padron.columns)}</p>",
                status=400
            )

        df_sge['cue_anexo_clean'] = (
            pd.to_numeric(df_sge[col_key_sge], errors='coerce')
            .fillna(0)
            .astype(int)
            .astype(str)
            .str.zfill(9)
        )

        df_resultado = pd.merge(
            df_sge,
            df_padron,
            on='cue_anexo_clean',
            how='left',
            suffixes=('_sge', '_padron')
        )

        df_resultado.drop(columns=['cue_anexo_clean'], inplace=True)

        # Generar todos los reportes estandarizados
        
        df_sec_ambito_mat = generar_reporte_sec_tec_bach_por_ambito(df_resultado, contar_establecimientos=False)
        df_sec_sector_mat = generar_reporte_sec_tec_bach_por_sector(df_resultado, contar_establecimientos=False)
        df_sec_ambito_est = generar_reporte_sec_tec_bach_por_ambito(df_resultado, contar_establecimientos=True)
        df_sec_sector_est = generar_reporte_sec_tec_bach_por_sector(df_resultado, contar_establecimientos=True)
        df_dinamica = generar_tabla_dinamica_region(df_resultado)
        df_establecimientos = generar_reporte_establecimientos(df_resultado)
        df_sector = generar_reporte_por_sector(df_resultado)
        df_mat_ambito = generar_reporte_matricula_por_ambito_y_tipo(df_resultado)
        df_mat_sector = generar_reporte_matricula_por_sector_y_tipo(df_resultado)

        nombre_usuario = request.POST.get('nombre_archivo', '').strip()
        if not nombre_usuario:
            nombre_final = "matricula_sge_con_padron.xlsx"
        else:
            nombre_limpio = "".join(c for c in nombre_usuario if c.isalnum() or c in (' ', '_', '-')).strip()
            if not nombre_limpio.endswith('.xlsx'):
                nombre_final = f"{nombre_limpio}.xlsx"
            else:
                nombre_final = nombre_limpio

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_resultado.to_excel(writer, index=False, sheet_name='Matricula_Enriquecida')
            df_dinamica.to_excel(writer, index=False, sheet_name='Totales_Por_Region')
            df_establecimientos.to_excel(writer, index=False, sheet_name='Establecimientos_Por_Region')
            df_sector.to_excel(writer, index=False, sheet_name='Establecimientos_Por_Sector')
            df_mat_ambito.to_excel(writer, index=False, sheet_name='Matricula_Por_Ambito_Y_Tipo')
            df_mat_sector.to_excel(writer, index=False, sheet_name='Matricula_Por_Sector_Y_Tipo')
            df_sec_ambito_mat.to_excel(writer, index=False, sheet_name='Sec_Tec_Bach_Ambito_Mat')
            df_sec_sector_mat.to_excel(writer, index=False, sheet_name='Sec_Tec_Bach_Sector_Mat')
            df_sec_ambito_est.to_excel(writer, index=False, sheet_name='Sec_Tec_Bach_Ambito_Est')
            df_sec_sector_est.to_excel(writer, index=False, sheet_name='Sec_Tec_Bach_Sector_Est')

        output.seek(0)

        response = HttpResponse(
            output.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="{nombre_final}"'
        return response

    return render(request, 'combinar_padron/cargar.html')