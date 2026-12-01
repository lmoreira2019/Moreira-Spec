package com.moreiraspec.mobile.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.util.Base64
import java.util.zip.Deflater

class Ms2DecoderTest {
    @Test
    fun decodeValidMs2Payload() {
        val sampleJson = """{"v":"2.0","dt":"01/12/2026 13:00:00","pc":"PC-TESTE","tp":"Notebook","md":"Samsung 550XDA","sn":"SN123","us":"Lucas","cpu":"i5-1135G7","gen":"11ª Geração","w11":"Sim","ram":"16 GB","rp":"2/2 slots","gpu":"Iris Xe","dsk":"SSD NVMe 500GB [Saudável]","so":"Windows 11","w10":0,"up":"1d 02h","re":0,"sug":["[MÉDIA] Reiniciar"]}"""
        val deflater = Deflater(Deflater.BEST_COMPRESSION)
        val input = sampleJson.toByteArray(Charsets.UTF_8)
        deflater.setInput(input)
        deflater.finish()
        val baos = ByteArrayOutputStream()
        val buf = ByteArray(1024)
        while (!deflater.finished()) {
            val n = deflater.deflate(buf)
            baos.write(buf, 0, n)
        }
        deflater.end()
        val encoded = "MS2:" + Base64.getUrlEncoder().encodeToString(baos.toByteArray())

        val decoded = Ms2Decoder.decode(encoded, "01/12/2026 13:01:00")
        assertEquals("PC-TESTE", decoded.hostname)
        assertEquals("Notebook", decoded.tipoEquipamento)
        assertEquals("11ª Geração", decoded.geracaoCpu)
        assertTrue(decoded.sugestoes.isNotEmpty())
    }
}
