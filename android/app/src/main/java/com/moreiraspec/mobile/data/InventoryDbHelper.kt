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
                compativel_win11 TEXT NOT NULL,
                ram_total TEXT NOT NULL,
                ram_perfil TEXT NOT NULL,
                gpu TEXT NOT NULL,
                discos TEXT NOT NULL,
                sistema_operacional TEXT NOT NULL,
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
        db.execSQL("DROP TABLE IF EXISTS $TABLE_MACHINES")
        onCreate(db)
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
            put("compativel_win11", machine.compativelWin11)
            put("ram_total", machine.ramTotal)
            put("ram_perfil", machine.ramPerfil)
            put("gpu", machine.gpu)
            put("discos", machine.discos)
            put("sistema_operacional", machine.sistemaOperacional)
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
            while (cursor.moveToNext()) {
                val sugArr = runCatching {
                    JSONArray(cursor.getString(cursor.getColumnIndexOrThrow("sugestoes_json")))
                }.getOrNull()
                val sugs = mutableListOf<String>()
                if (sugArr != null) {
                    for (i in 0 until sugArr.length()) {
                        sugs.add(sugArr.optString(i, ""))
                    }
                }
                list.add(
                    ScannedMachine(
                        id = cursor.getLong(cursor.getColumnIndexOrThrow("id")),
                        cliente = cursor.getString(cursor.getColumnIndexOrThrow("cliente")),
                        setor = cursor.getString(cursor.getColumnIndexOrThrow("setor")),
                        hostname = cursor.getString(cursor.getColumnIndexOrThrow("hostname")),
                        tipoEquipamento = cursor.getString(cursor.getColumnIndexOrThrow("tipo_equipamento")),
                        modeloEquipamento = cursor.getString(cursor.getColumnIndexOrThrow("modelo_equipamento")),
                        serviceTag = cursor.getString(cursor.getColumnIndexOrThrow("service_tag")),
                        usuario = cursor.getString(cursor.getColumnIndexOrThrow("usuario")),
                        cpu = cursor.getString(cursor.getColumnIndexOrThrow("cpu")),
                        geracaoCpu = cursor.getString(cursor.getColumnIndexOrThrow("geracao_cpu")),
                        compativelWin11 = cursor.getString(cursor.getColumnIndexOrThrow("compativel_win11")),
                        ramTotal = cursor.getString(cursor.getColumnIndexOrThrow("ram_total")),
                        ramPerfil = cursor.getString(cursor.getColumnIndexOrThrow("ram_perfil")),
                        gpu = cursor.getString(cursor.getColumnIndexOrThrow("gpu")),
                        discos = cursor.getString(cursor.getColumnIndexOrThrow("discos")),
                        sistemaOperacional = cursor.getString(cursor.getColumnIndexOrThrow("sistema_operacional")),
                        ehWin10 = cursor.getInt(cursor.getColumnIndexOrThrow("eh_win10")) == 1,
                        uptime = cursor.getString(cursor.getColumnIndexOrThrow("uptime")),
                        precisaReiniciar = cursor.getInt(cursor.getColumnIndexOrThrow("precisa_reiniciar")) == 1,
                        sugestoes = sugs,
                        coletadoEmPc = cursor.getString(cursor.getColumnIndexOrThrow("coletado_em_pc")),
                        lidoEmCelular = cursor.getString(cursor.getColumnIndexOrThrow("lido_em_celular")),
                        fotoPath = cursor.getString(cursor.getColumnIndexOrThrow("foto_path")),
                    )
                )
            }
        }
        return list
    }

    fun deleteMachine(machine: ScannedMachine) {
        machine.fotoPath?.let { path ->
            runCatching { File(path).delete() }
        }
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
        private const val DB_VERSION = 1
        private const val TABLE_MACHINES = "scanned_machines"
    }
}
