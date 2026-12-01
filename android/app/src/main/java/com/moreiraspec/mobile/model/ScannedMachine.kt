package com.moreiraspec.mobile.model

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.Base64
import java.util.zip.Inflater

data class ScannedMachine(
    val id: Long = 0L,
    val cliente: String = "",
    val setor: String = "",
    val hostname: String,
    val tipoEquipamento: String,
    val modeloEquipamento: String,
    val serviceTag: String,
    val usuario: String,
    val cpu: String,
    val geracaoCpu: String,
    val compativelWin11: String,
    val ramTotal: String,
    val ramPerfil: String,
    val gpu: String,
    val discos: String,
    val sistemaOperacional: String,
    val ehWin10: Boolean,
    val uptime: String,
    val precisaReiniciar: Boolean,
    val sugestoes: List<String>,
    val coletadoEmPc: String,
    val lidoEmCelular: String,
    val fotoPath: String? = null,
)

object Ms2Decoder {
    fun decode(rawQr: String, lidoEm: String): ScannedMachine {
        val text = rawQr.trim()
        if (!text.startsWith("MS2:")) {
            throw IllegalArgumentException("QR Code inválido. Aponte para o QR Code do Moreira Spec.")
        }

        val b64 = text.substring(4)
        val compressed = Base64.getUrlDecoder().decode(b64)

        val inflater = Inflater()
        val out = ByteArrayOutputStream()
        try {
            inflater.setInput(compressed)
            val buffer = ByteArray(4096)
            while (!inflater.finished()) {
                val count = inflater.inflate(buffer)
                if (count == 0 && inflater.needsInput()) break
                out.write(buffer, 0, count)
            }
        } finally {
            inflater.end()
        }

        val jsonStr = out.toString("UTF-8")
        val obj = JSONObject(jsonStr)

        val sugList = mutableListOf<String>()
        val sugArr: JSONArray? = obj.optJSONArray("sug")
        if (sugArr != null) {
            for (i in 0 until sugArr.length()) {
                val item = sugArr.optString(i, "").trim()
                if (item.isNotEmpty()) sugList.add(item)
            }
        }

        return ScannedMachine(
            hostname = obj.optString("pc", "Desconhecido"),
            tipoEquipamento = obj.optString("tp", "PC"),
            modeloEquipamento = obj.optString("md", "N/A"),
            serviceTag = obj.optString("sn", "N/A"),
            usuario = obj.optString("us", "N/A"),
            cpu = obj.optString("cpu", "N/A"),
            geracaoCpu = obj.optString("gen", "N/A"),
            compativelWin11 = obj.optString("w11", "Verificar"),
            ramTotal = obj.optString("ram", "N/A"),
            ramPerfil = obj.optString("rp", "N/A"),
            gpu = obj.optString("gpu", "N/A"),
            discos = obj.optString("dsk", "N/A"),
            sistemaOperacional = obj.optString("so", "Windows"),
            ehWin10 = obj.optInt("w10", 0) == 1,
            uptime = obj.optString("up", "N/A"),
            precisaReiniciar = obj.optInt("re", 0) == 1,
            sugestoes = sugList,
            coletadoEmPc = obj.optString("dt", ""),
            lidoEmCelular = lidoEm,
        )
    }
}
