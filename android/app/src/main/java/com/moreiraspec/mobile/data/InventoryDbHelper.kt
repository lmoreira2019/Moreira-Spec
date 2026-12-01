package com.moreiraspec.mobile.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.moreiraspec.mobile.model.ScannedMachine
import org.json.JSONArray
import java.io.File

class InventoryDbHelper(private val context: Context) :
    SQLiteOpenHelper(context, DB_NAME, null, DB_VERSION) {

    private val prefs = context.getSharedPreferences("moreira_spec_prefs", Context.MODE_PRIVATE)

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE $TABLE_MACHINES (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente TEXT NOT NULL,
                setor TEXT NOT NULL,
                hostname TEXT NOT NULL,
                tipo_equipamento TEXT NOT NULL,
                modelo_equipamento TEXT NOT NULL,
                service_tag TEXT NOT NULL,
                usuario TEXT NOT NULL,
                cpu TEXT NOT NULL,
                geracao_cpu TEXT NOT NULL,
                nucleos_freq TEXT NOT NULL DEFAULT 'N/A',
                temperatura_cpu TEXT NOT NULL DEFAULT 'N/A',
                compativel_win11 TEXT NOT NULL,
                placa_mae TEXT NOT NULL DEFAULT 'N/A',
                bios TEXT NOT NULL DEFAULT 'N/A',
                ram_total TEXT NOT NULL,
                ram_perfil TEXT NOT NULL,
                ram_modulos TEXT NOT NULL DEFAULT 'N/A',
                gpu TEXT NOT NULL,
                discos TEXT NOT NULL,
                particoes TEXT NOT NULL DEFAULT 'N/A',
                sistema_operacional TEXT NOT NULL,
                build_so TEXT NOT NULL DEFAULT 'N/A',
                bateria TEXT NOT NULL DEFAULT 'N/A',
                eh_win10 INTEGER NOT NULL DEFAULT 0,
                uptime TEXT NOT NULL,
                precisa_reiniciar INTEGER NOT NULL DEFAULT 0,
                sugestoes_json TEXT NOT NULL,
                coletado_em_pc TEXT NOT NULL,
                lido_em_celular TEXT NOT NULL,
                foto_path TEXT
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            val newCols = listOf(
                "nucleos_freq TEXT NOT NULL DEFAULT 'N/A'",
                "temperatura_cpu TEXT NOT NULL DEFAULT 'N/A'",
                "placa_mae TEXT NOT NULL DEFAULT 'N/A'",
                "bios TEXT NOT NULL DEFAULT 'N/A'",
                "ram_modulos TEXT NOT NULL DEFAULT 'N/A'",
                "particoes TEXT NOT NULL DEFAULT 'N/A'",
                "build_so TEXT NOT NULL DEFAULT 'N/A'",
                "bateria TEXT NOT NULL DEFAULT 'N/A'",
            )
            newCols.forEach { colDef ->
                runCatching { db.execSQL("ALTER TABLE $TABLE_MACHINES ADD COLUMN $colDef") }
            }
        }
    }

    fun getLastClient(): String = prefs.getString("last_client", "") ?: ""

    fun saveLastClient(cliente: String) {
        prefs.edit().putString("last_client", cliente.trim()).apply()
    }

    fun insertMachine(machine: ScannedMachine): Long {
        val values = ContentValues().apply {
            put("cliente", machine.cliente)
            put("setor", machine.setor)
            put("hostname", machine.hostname)
            put("tipo_equipamento", machine.tipoEquipamento)
            put("modelo_equipamento", machine.modeloEquipamento)
            put("service_tag", machine.serviceTag)
            put("usuario", machine.usuario)
            put("cpu", machine.cpu)
            put("geracao_cpu", machine.geracaoCpu)
            put("nucleos_freq", machine.nucleosFreq)
            put("temperatura_cpu", machine.temperaturaCpu)
            put("compativel_win11", machine.compativelWin11)
            put("placa_mae", machine.placaMae)
            put("bios", machine.bios)
            put("ram_total", machine.ramTotal)
            put("ram_perfil", machine.ramPerfil)
            put("ram_modulos", machine.ramModulos)
            put("gpu", machine.gpu)
            put("discos", machine.discos)
            put("particoes", machine.particoes)
            put("sistema_operacional", machine.sistemaOperacional)
            put("build_so", machine.buildSo)
            put("bateria", machine.bateria)
            put("eh_win10", if (machine.ehWin10) 1 else 0)
            put("uptime", machine.uptime)
            put("precisa_reiniciar", if (machine.precisaReiniciar) 1 else 0)
            put("sugestoes_json", JSONArray(machine.sugestoes).toString())
            put("coletado_em_pc", machine.coletadoEmPc)
            put("lido_em_celular", machine.lidoEmCelular)
            put("foto_path", machine.fotoPath)
        }
        return writableDatabase.insert(TABLE_MACHINES, null, values)
    }

    fun getAllMachines(): List<ScannedMachine> {
        val list = mutableListOf<ScannedMachine>()
        readableDatabase.rawQuery(
            "SELECT * FROM $TABLE_MACHINES ORDER BY id DESC",
            null
        ).use { cursor ->
            fun strCol(name: String, fallback: String = "N/A"): String {
                val idx = cursor.getColumnIndex(name)
                return if (idx >= 0 && !cursor.isNull(idx)) cursor.getString(idx) else fallback
            }

            while (cursor.moveToNext()) {
                val sugArr = runCatching { JSONArray(strCol("sugestoes_json", "[]")) }.getOrNull()
                val sugs = mutableListOf<String>()
                if (sugArr != null) {
                    for (i in 0 until sugArr.length()) {
                        sugs.add(sugArr.optString(i, ""))
                    }
                }
                list.add(
                    ScannedMachine(
                        id = cursor.getLong(cursor.getColumnIndexOrThrow("id")),
                        cliente = strCol("cliente", ""),
                        setor = strCol("setor", ""),
                        hostname = strCol("hostname"),
                        tipoEquipamento = strCol("tipo_equipamento"),
                        modeloEquipamento = strCol("modelo_equipamento"),
                        serviceTag = strCol("service_tag"),
                        usuario = strCol("usuario"),
                        cpu = strCol("cpu"),
                        geracaoCpu = strCol("geracao_cpu"),
                        nucleosFreq = strCol("nucleos_freq"),
                        temperaturaCpu = strCol("temperatura_cpu"),
                        compativelWin11 = strCol("compativel_win11"),
                        placaMae = strCol("placa_mae"),
                        bios = strCol("bios"),
                        ramTotal = strCol("ram_total"),
                        ramPerfil = strCol("ram_perfil"),
                        ramModulos = strCol("ram_modulos"),
                        gpu = strCol("gpu"),
                        discos = strCol("discos"),
                        particoes = strCol("particoes"),
                        sistemaOperacional = strCol("sistema_operacional"),
                        buildSo = strCol("build_so"),
                        bateria = strCol("bateria"),
                        ehWin10 = cursor.getInt(cursor.getColumnIndexOrThrow("eh_win10")) == 1,
                        uptime = strCol("uptime"),
                        precisaReiniciar = cursor.getInt(cursor.getColumnIndexOrThrow("precisa_reiniciar")) == 1,
                        sugestoes = sugs,
                        coletadoEmPc = strCol("coletado_em_pc", ""),
                        lidoEmCelular = strCol("lido_em_celular", ""),
                        fotoPath = cursor.getColumnIndex("foto_path").let { i ->
                            if (i >= 0 && !cursor.isNull(i)) cursor.getString(i) else null
                        },
                    )
                )
            }
        }
        return list
    }

    fun deleteMachine(machine: ScannedMachine) {
        machine.fotoPath?.let { path -> runCatching { File(path).delete() } }
        writableDatabase.delete(TABLE_MACHINES, "id = ?", arrayOf(machine.id.toString()))
    }

    fun clearAll() {
        getAllMachines().forEach { m ->
            m.fotoPath?.let { path -> runCatching { File(path).delete() } }
        }
        writableDatabase.delete(TABLE_MACHINES, null, null)
    }

    companion object {
        private const val DB_NAME = "moreiraspec_mobile.db"
        private const val DB_VERSION = 2
        private const val TABLE_MACHINES = "scanned_machines"
    }
}
