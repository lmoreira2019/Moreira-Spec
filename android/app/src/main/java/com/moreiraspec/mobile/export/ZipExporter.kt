package com.moreiraspec.mobile.export

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import com.moreiraspec.mobile.model.ScannedMachine
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

object ZipExporter {

    private val FORMULA_PREFIXES = setOf('=', '+', '-', '@', '\t', '\r')

    fun sanitizeId(raw: String, fallback: String = "PC"): String {
        val cleaned = raw.trim().replace(Regex("[^A-Za-z0-9._-]+"), "_").trim('.', '_', '-')
        return if (cleaned.isEmpty()) fallback else cleaned.take(48)
    }

    private fun csvCell(value: Any?): String {
        val raw = (value?.toString() ?: "").replace("\r", " ").replace("\n", " ").trim()
        val safe = if (raw.isNotEmpty() && raw[0] in FORMULA_PREFIXES) "'$raw" else raw
        return "\"" + safe.replace("\"", "\"\"") + "\""
    }

    private fun htmlEsc(value: String): String {
        return value
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\"", "&quot;")
    }

    /**
     * Redimensiona e comprime foto da câmera para JPEG <= 1280px (~150-250 KB)
     * e grava na pasta privada filesDir/fotos/.
     */
    fun compressAndSavePhoto(
        context: Context,
        rawPhotoFile: File,
        cliente: String,
        hostname: String,
    ): File {
        val fotosDir = File(context.filesDir, "fotos").apply { mkdirs() }
        val ts = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.getDefault()).format(Date())
        val cliPart = sanitizeId(cliente, "Cliente")
        val pcPart = sanitizeId(hostname, "PC")
        val destFile = File(fotosDir, "${cliPart}_${pcPart}_${ts}.jpg")

        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(rawPhotoFile.absolutePath, bounds)

        val maxSide = 1280
        var sampleSize = 1
        while (bounds.outWidth / sampleSize > maxSide * 2 || bounds.outHeight / sampleSize > maxSide * 2) {
            sampleSize *= 2
        }

        val decodeOpts = BitmapFactory.Options().apply { inSampleSize = sampleSize }
        var bmp = BitmapFactory.decodeFile(rawPhotoFile.absolutePath, decodeOpts)
            ?: throw IllegalStateException("Não foi possível processar a imagem capturada.")

        // Corrige rotação EXIF da câmera
        val rotation = runCatching {
            val exif = ExifInterface(rawPhotoFile.absolutePath)
            when (exif.getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
                ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                else -> 0f
            }
        }.getOrDefault(0f)

        val scale = minOf(1f, maxSide.toFloat() / maxOf(bmp.width, bmp.height).toFloat())
        if (rotation != 0f || scale < 1f) {
            val matrix = Matrix().apply {
                if (scale < 1f) postScale(scale, scale)
                if (rotation != 0f) postRotate(rotation)
            }
            val transformed = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, matrix, true)
            if (transformed != bmp) bmp.recycle()
            bmp = transformed
        }

        FileOutputStream(destFile).use { fos ->
            bmp.compress(Bitmap.CompressFormat.JPEG, 82, fos)
        }
        bmp.recycle()
        runCatching { rawPhotoFile.delete() }
        return destFile
    }

    /**
     * Gera pacote único .ZIP contendo:
     * - inventario.csv (UTF-8 BOM + ';', pronto para Excel PT-BR)
     * - relatorio.html (visual com miniaturas das fotos)
     * - pasta fotos/ com as imagens JPEG
     */
    fun exportToZip(context: Context, machines: List<ScannedMachine>): File {
        val exportsDir = File(context.cacheDir, "exports").apply { mkdirs() }
        val ts = SimpleDateFormat("yyyy-MM-dd_HHmm", Locale.getDefault()).format(Date())
        val zipFile = File(exportsDir, "Inventario_MoreiraSpec_$ts.zip")

        val csvBuilder = StringBuilder()
        csvBuilder.append('\uFEFF')
        val headers = listOf(
            "Cliente", "Setor", "Computador", "Tipo", "Modelo_Equipamento", "Service_Tag",
            "Usuario", "Sistema_Operacional", "Build_SO", "Alerta_Win10",
            "Processador", "Geracao_CPU", "Nucleos_Frequencia", "Temperatura_CPU", "Win11_Compativel",
            "Placa_Mae", "BIOS", "RAM_Total", "Perfil_RAM", "Modulos_RAM",
            "GPU", "Discos_Saude", "Particoes", "Bateria",
            "Uptime", "Sugestao_Reiniciar", "Sugestoes_Upgrade", "Data_Leitura", "Foto"
        )
        csvBuilder.append(headers.joinToString(";") { csvCell(it) }).append("\r\n")

        val htmlCards = StringBuilder()
        ZipOutputStream(FileOutputStream(zipFile)).use { zos ->
            val usedPhotoNames = mutableSetOf<String>()

            machines.forEachIndexed { idx, m ->
                var zipPhotoRel = ""
                val srcFoto = m.fotoPath?.let { File(it) }
                if (srcFoto != null && srcFoto.isFile) {
                    var entryName = srcFoto.name
                    if (!usedPhotoNames.add(entryName)) {
                        entryName = "${idx + 1}_$entryName"
                        usedPhotoNames.add(entryName)
                    }
                    zipPhotoRel = "fotos/$entryName"
                    zos.putNextEntry(ZipEntry(zipPhotoRel))
                    srcFoto.inputStream().use { it.copyTo(zos) }
                    zos.closeEntry()
                }

                val row = listOf(
                    m.cliente.ifEmpty { "Não informado" },
                    m.setor.ifEmpty { "Não informado" },
                    m.hostname,
                    m.tipoEquipamento,
                    m.modeloEquipamento,
                    m.serviceTag,
                    m.usuario,
                    m.sistemaOperacional,
                    m.buildSo,
                    if (m.ehWin10) "SIM - Fim de Suporte" else "Não",
                    m.cpu,
                    m.geracaoCpu,
                    m.nucleosFreq,
                    m.temperaturaCpu,
                    m.compativelWin11,
                    m.placaMae,
                    m.bios,
                    m.ramTotal,
                    m.ramPerfil,
                    m.ramModulos,
                    m.gpu,
                    m.discos,
                    m.particoes,
                    m.bateria,
                    m.uptime,
                    if (m.precisaReiniciar) "Recomendado Reiniciar" else "OK",
                    m.sugestoes.joinToString(" | ").ifEmpty { "Nenhum upgrade urgente" },
                    m.lidoEmCelular,
                    zipPhotoRel.ifEmpty { "Sem foto" },
                )
                csvBuilder.append(row.joinToString(";") { csvCell(it) }).append("\r\n")

                val badges = buildString {
                    if (m.ehWin10) append("""<span class="tag danger">Win 10 Fim de Suporte</span>""")
                    if (m.precisaReiniciar) append("""<span class="tag warn">Reiniciar</span>""")
                    if (!m.ehWin10 && !m.precisaReiniciar) append("""<span class="tag ok">OK</span>""")
                }
                val fotoHtml = if (zipPhotoRel.isNotEmpty()) {
                    """<div class="photo"><a href="$zipPhotoRel" target="_blank"><img src="$zipPhotoRel" alt="${htmlEsc(m.hostname)}"/></a></div>"""
                } else {
                    ""
                }
                val sugsHtml = if (m.sugestoes.isNotEmpty()) {
                    "<p><strong>Sugestões:</strong> ${htmlEsc(m.sugestoes.joinToString(" • "))}</p>"
                } else {
                    ""
                }
                htmlCards.append(
                    """
                    <div class="card">
                      <div class="card-head">
                        <div>
                          <h3>${htmlEsc(m.hostname)} <small>(${htmlEsc(m.tipoEquipamento)})</small></h3>
                          <span class="meta">Cliente: <strong>${htmlEsc(m.cliente.ifEmpty { "-" })}</strong> &bull; Setor: <strong>${htmlEsc(m.setor.ifEmpty { "-" })}</strong> &bull; Usuário: <strong>${htmlEsc(m.usuario)}</strong> &bull; Lido em: ${htmlEsc(m.lidoEmCelular)}</span>
                        </div>
                        <div>$badges</div>
                      </div>
                      <div class="card-body">
                        <div class="info">
                          <p><strong>Equipamento:</strong> ${htmlEsc(m.modeloEquipamento)} &bull; <strong>Serial:</strong> ${htmlEsc(m.serviceTag)} &bull; <strong>Bateria:</strong> ${htmlEsc(m.bateria)}</p>
                          <p><strong>Placa-Mãe:</strong> ${htmlEsc(m.placaMae)} &bull; <strong>BIOS:</strong> ${htmlEsc(m.bios)}</p>
                          <p><strong>CPU:</strong> ${htmlEsc(m.cpu)} (${htmlEsc(m.geracaoCpu)} | ${htmlEsc(m.nucleosFreq)} | Temp: ${htmlEsc(m.temperaturaCpu)} | Win 11: ${htmlEsc(m.compativelWin11)})</p>
                          <p><strong>RAM:</strong> ${htmlEsc(m.ramTotal)} (${htmlEsc(m.ramPerfil)})</p>
                          <p><strong>Módulos RAM:</strong> ${htmlEsc(m.ramModulos)}</p>
                          <p><strong>GPU:</strong> ${htmlEsc(m.gpu)}</p>
                          <p><strong>Discos:</strong> ${htmlEsc(m.discos)}</p>
                          <p><strong>Partições:</strong> ${htmlEsc(m.particoes)}</p>
                          <p><strong>Sistema:</strong> ${htmlEsc(m.sistemaOperacional)} (${htmlEsc(m.buildSo)}) &bull; <strong>Uptime:</strong> ${htmlEsc(m.uptime)}</p>
                          $sugsHtml
                        </div>
                        $fotoHtml
                      </div>
                    </div>
                    """.trimIndent()
                )
            }

            zos.putNextEntry(ZipEntry("inventario.csv"))
            zos.write(csvBuilder.toString().toByteArray(Charsets.UTF_8))
            zos.closeEntry()

            val htmlDoc = """
                <!DOCTYPE html>
                <html lang="pt-BR">
                <head>
                  <meta charset="UTF-8"/>
                  <title>Inventário Moreira Spec ($ts)</title>
                  <style>
                    body{font-family:"Segoe UI",sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:28px;}
                    h1{color:#38bdf8;margin-bottom:4px;} .sub{color:#94a3b8;margin-bottom:24px;}
                    .card{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:18px;margin-bottom:16px;}
                    .card-head{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid #334155;padding-bottom:10px;margin-bottom:12px;}
                    .card-head h3{margin:0;color:#f8fafc;} .card-head small{color:#38bdf8;font-weight:600;}
                    .meta{color:#94a3b8;font-size:13px;}
                    .card-body{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap;}
                    .info{flex:1;min-width:280px;font-size:14px;line-height:1.55;} .info p{margin:4px 0;color:#cbd5e1;} .info strong{color:#f8fafc;}
                    .photo img{width:220px;max-height:170px;object-fit:cover;border-radius:8px;border:1px solid #475569;}
                    .tag{display:inline-block;padding:3px 9px;border-radius:6px;font-size:11px;font-weight:700;margin-left:6px;}
                    .ok{background:#10b981;color:#fff;} .warn{background:#f59e0b;color:#0f172a;} .danger{background:#ef4444;color:#fff;}
                    @media print{body{background:#fff;color:#000;} .card{background:#fff;border-color:#cbd5e1;} .info p,.meta{color:#334155;} .info strong,.card-head h3{color:#000;}}
                  </style>
                </head>
                <body>
                  <h1>MOREIRA SPEC — Inventário Consolidado</h1>
                  <div class="sub">Gerado em $ts &bull; Total de máquinas: ${machines.size}</div>
                  $htmlCards
                </body>
                </html>
            """.trimIndent()

            zos.putNextEntry(ZipEntry("relatorio.html"))
            zos.write(htmlDoc.toByteArray(Charsets.UTF_8))
            zos.closeEntry()
        }

        return zipFile
    }
}
