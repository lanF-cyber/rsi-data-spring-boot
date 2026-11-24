package com.horsecoder.common.whuTalent.core.flow.Run.code;

import cc.eamon.open.flow.core.FlowEngine;
import cc.eamon.open.flow.core.stereotype.Flow;
import cc.eamon.open.flow.spring.FlowComponent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.horsecoder.common.whuTalent.core.flow.Skills.code.CosqlHarnessSkills;

@FlowComponent
public class FlowCodeRun {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final String COURSE = "@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN";
    private static final String CANVAS = "@com.horsecoder.common.whuTalent.dataTesting.core/FLOW_RUN";

    @Flow("FLOW_CODE_RUN")
    public void courseCanvas(String structure) throws Exception {
        JsonNode canvas = readCanvas(structure);
        FlowEngine engine = FlowEngine.instance();
        String target;
        switch (canvas.get("elements").size()) {
            case 1:
                target = "@cn.edu.whu/FLOW_CONCAT";
                engine.register("text1", "你今天真").register("text2", "帅");
                break;
            case 2:
                target = "@cn.edu.whu/FLOW_ADD_ABS";
                engine.register("num1", -10.6494).register("num2", 5.0);
                break;
            default:
                throw new IllegalArgumentException("The course example accepts one or two canvas elements");
        }
        Object result = engine.run(target).retrieveFlowResults(target).get("result");
        engine.register(COURSE, "result", result.toString());
    }

    @Flow("FLOW_CODE_CANVAS_RUN")
    public void projectCanvas(String structure) throws Exception {
        JsonNode canvas = readCanvas(structure);
        FlowEngine engine = FlowEngine.instance();
        String result;
        if ("cosql-harness".equals(canvas.path("id").asText())) {
            String flow = CosqlHarnessSkills.HARNESS;
            result = (String) engine.register("structure", structure).run(flow).retrieveFlowResults(flow).get("result");
        } else {
            result = "elements=" + canvas.get("elements").size() + ", links=" + canvas.get("links").size();
        }
        engine.register(CANVAS, "result", result);
    }

    private static JsonNode readCanvas(String structure) throws Exception {
        JsonNode canvas = JSON.readTree(structure);
        if (canvas == null || !canvas.path("elements").isArray() || !canvas.path("links").isArray()) {
            throw new IllegalArgumentException("Expected canvas arrays: elements and links");
        }
        return canvas;
    }
}
