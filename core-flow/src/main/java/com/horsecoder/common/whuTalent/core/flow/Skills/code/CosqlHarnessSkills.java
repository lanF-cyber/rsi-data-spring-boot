package com.horsecoder.common.whuTalent.core.flow.Skills.code;

import cc.eamon.open.flow.core.FlowEngine;
import cc.eamon.open.flow.core.stereotype.Flow;
import cc.eamon.open.flow.spring.FlowComponent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;

@FlowComponent
public class CosqlHarnessSkills {
    public static final String HARNESS = "@training.cosql/FLOW_HARNESS";
    private static final ObjectMapper JSON = new ObjectMapper();

    @Flow("FLOW_CODE_COSQL_DISPATCH")
    public void dispatch(String structure) throws IOException {
        JsonNode canvas = JSON.readTree(structure);
        if (canvas == null || !"cosql-harness".equals(canvas.path("id").asText())) {
            throw new IllegalArgumentException("Expected a CoSQL harness canvas");
        }
        URL worker = new URL("http://127.0.0.1:3216/dispatch");
        HttpURLConnection connection = (HttpURLConnection) worker.openConnection(Proxy.NO_PROXY);
        connection.setInstanceFollowRedirects(false);
        connection.setRequestMethod("POST");
        connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        connection.setConnectTimeout(3000);
        connection.setReadTimeout(8000);
        connection.setDoOutput(true);
        try {
            try (OutputStream body = connection.getOutputStream()) {
                JSON.writeValue(body, canvas);
            }
            if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                throw new IOException("CoSQL worker returned HTTP " + connection.getResponseCode());
            }
            try (InputStream body = connection.getInputStream()) {
                JsonNode response = JSON.readTree(body);
                if (response == null || !response.isObject()) {
                    throw new IOException("Missing CoSQL worker receipt");
                }
                FlowEngine.instance().register("receipt", response.toString());
            }
        } finally {
            connection.disconnect();
        }
    }

    @Flow("FLOW_CODE_COSQL_CHECK_RECEIPT")
    public void checkReceipt(String structure, String receipt) throws IOException {
        JsonNode canvas = JSON.readTree(structure);
        JsonNode response = JSON.readTree(receipt);
        if (canvas == null || response == null || !response.isObject()
                || !"cosql-harness".equals(canvas.path("id").asText())
                || !canvas.path("ticket").asText().matches("[0-9a-f]{32}")
                || !("replay".equals(canvas.path("mode").asText()) || "live".equals(canvas.path("mode").asText()))
                || !canvas.path("ticket").equals(response.path("ticket"))
                || !canvas.path("mode").equals(response.path("mode")) || !canvas.path("elements").isArray()) {
            throw new IllegalArgumentException("Receipt does not match the request");
        }
        boolean lookup = false;
        for (JsonNode element : canvas.get("elements")) {
            if ("lookup_value".equals(element.path("id").asText())) lookup = true;
        }
        if (!(lookup ? "on" : "off").equals(response.path("lookup").asText())) {
            throw new IllegalArgumentException("Lookup setting does not match the canvas");
        }
        String state = response.path("state").asText();
        if ("complete".equals(state)) {
            JsonNode checks = response.path("checks_used");
            if (!checks.isIntegralNumber() || !checks.canConvertToInt() || checks.asInt() < 0 || checks.asInt() > 3
                    || !response.path("check_limit").isInt() || response.path("check_limit").intValue() != 3
                    || !response.path("rows").isIntegralNumber() || !response.path("rows").canConvertToInt()
                    || response.path("rows").asInt() < 0
                    || !response.path("set_match").isBoolean()) {
                throw new IllegalArgumentException("Incomplete CoSQL result or lookup limit exceeded");
            }
        } else if (!"running".equals(state) && !"failed".equals(state)) {
            throw new IllegalArgumentException("Unknown CoSQL run state");
        }
        ((ObjectNode) response).put("receipt_checked", true);
        FlowEngine.instance().register("result", response.toString());
    }
}
