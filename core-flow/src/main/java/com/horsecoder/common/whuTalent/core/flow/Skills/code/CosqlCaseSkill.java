package com.horsecoder.common.whuTalent.core.flow.Skills.code;

import cc.eamon.open.flow.core.FlowEngine;
import cc.eamon.open.flow.core.stereotype.Flow;
import cc.eamon.open.flow.spring.FlowComponent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.io.IOException;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Bind a course visual-core view to the question and policy declared by its native case flow. */
@FlowComponent
public class CosqlCaseSkill {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final Pattern TURN = Pattern.compile("dev(\\d+)_turn([1-9]\\d*)");

    @Flow("FLOW_CODE_COSQL_BIND_CASE")
    public void bind(String caseInput, String expectedView, String questionId, String strategy) throws IOException {
        JsonNode view = JSON.readTree(caseInput);
        Matcher turn = TURN.matcher(questionId);
        boolean study = "study".equals(strategy) || "report_case".equals(strategy);
        if (view == null || !expectedView.equals(view.path("id").asText()) || (!study && !turn.matches())
                || !view.path("elements").isArray() || !view.path("links").isArray()) {
            throw new IllegalArgumentException("The selected case flow and the frontend view must match");
        }
        ObjectNode run = JSON.createObjectNode();
        run.put("id", "cosql-harness");
        run.put("reviewCase", expectedView);
        run.put("arm", strategy);
        for (String field : new String[]{"ticket", "mode", "operation"}) {
            run.put(field, view.path(field).asText());
        }
        if (study) {
            run.put("experiment", strategy);
            run.put("questionId", questionId);
            if (view.has("view")) {
                run.set("view", view.get("view"));
            }
        } else if ("v3".equals(strategy)) {
            run.put("experiment", "versions");
            run.put("dialogue", Integer.parseInt(turn.group(1)));
            run.put("last", Integer.parseInt(turn.group(2)));
        } else if ("selected".equals(strategy)) {
            run.put("experiment", "scope");
            run.put("questionId", questionId);
            run.put("case", "original");
            run.put("parent", "");
        } else {
            throw new IllegalArgumentException("Unknown case strategy");
        }
        ArrayNode elements = run.putArray("elements");
        for (JsonNode node : view.path("elements")) {
            elements.addObject().put("id", node.path("id").asText());
        }
        ArrayNode links = run.putArray("links");
        for (JsonNode edge : view.path("links")) {
            ObjectNode link = links.addObject();
            link.put("fromElementId", edge.path("fromElementId").asText());
            link.put("toElementId", edge.path("toElementId").asText());
            String quote = edge.path("name").asText("");
            if (!quote.isEmpty()) {
                link.put("cue", quote);
            }
        }
        FlowEngine.instance().register("structure", run.toString());
    }
}
