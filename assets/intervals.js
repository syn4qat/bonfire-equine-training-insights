window.dash_clientside = window.dash_clientside || {};

window.dash_clientside.bonfire = {
    syncTimelines(heart, combined, stride, frequency, session, selection, heartFigure,
                  combinedFigure, strideFigure, frequencyFigure, viewport) {
        const skip = window.dash_clientside.no_update;
        const events = [heart, combined, stride, frequency];
        const figures = [heartFigure, combinedFigure, strideFigure, frequencyFigure];
        if (!session || figures.some(figure => !figure)) {
            return [...figures.map(() => skip), skip];
        }

        const ids = ["heart-timeline", "gait-heart-timeline", "stride-timeline", "frequency-timeline"];
        const trigger = window.dash_clientside.callback_context.triggered_id;
        const source = ids.indexOf(trigger);
        const padding = Math.max(session.end * 0.02, 0.5);
        const fullRange = [-padding, session.end + padding];
        const savedRange = viewport?.key === session.key ? viewport.range : fullRange;
        let range = savedRange;
        if (source !== -1) {
            const event = events[source];
            if (event?.["xaxis.autorange"] === true) {
                range = fullRange;
            } else if (Array.isArray(event?.["xaxis.range"])) {
                range = event["xaxis.range"];
            } else if (Number.isFinite(event?.["xaxis.range[0]"]) && Number.isFinite(event?.["xaxis.range[1]"])) {
                range = [event["xaxis.range[0]"], event["xaxis.range[1]"]];
            } else {
                return [...figures.map(() => skip), skip];
            }
        }

        const sameRange = (first, second) =>
            first?.length === 2 && second?.length === 2 &&
            Math.abs(first[0] - second[0]) < 1e-8 && Math.abs(first[1] - second[1]) < 1e-8;
        const selected = selection?.key === session.key ? selection.range : null;
        const highlight = selected ? [{
            type: "rect", xref: "x", yref: "paper",
            x0: selected[0], x1: selected[1], y0: 0, y1: 1,
            fillcolor: "rgba(9,105,88,0.12)", line: {width: 0}, layer: "below"
        }] : [];

        const updated = figures.map((figure, index) => {
            const layout = figure.layout;
            const hasHighlight = layout.shapes?.length > 0;
            const sameSelection = selected ?
                sameRange([layout.shapes?.[0]?.x0, layout.shapes?.[0]?.x1], selected) : !hasHighlight;
            if (sameSelection && sameRange(layout.xaxis?.range, range)) {
                return skip;
            }
            // The originating plot already applied a regular zoom. Avoid resetting its y-axis.
            if (source === index && sameSelection && !events[source]?.["xaxis.autorange"]) {
                return skip;
            }
            return {
                ...figure,
                layout: {...layout, xaxis: {...layout.xaxis, range, autorange: false}, shapes: highlight}
            };
        });
        const newViewport = viewport?.key === session.key && sameRange(viewport.range, range) ?
            skip : {key: session.key, range};
        return [...updated, newViewport];
    },

    selectInterval(apply, useView, reset, session, start, end, viewport, selection) {
        const skip = window.dash_clientside.no_update;
        if (!session) {
            return [skip, skip, skip, skip];
        }

        const trigger = window.dash_clientside.callback_context.triggered_id;
        if (trigger === "interval-data" || !trigger) {
            if (selection?.key === session.key) {
                const [from, to] = selection.range || [0, session.end];
                return [skip, from, to, ""];
            }
            return [{key: session.key, range: null}, 0, session.end, ""];
        }
        if (trigger === "interval-reset") {
            return [{key: session.key, range: null}, 0, session.end, ""];
        }
        if (trigger === "interval-use-view") {
            const visible = viewport?.key === session.key ? viewport.range : [0, session.end];
            start = Math.max(0, visible[0]);
            end = Math.min(session.end, visible[1]);
        }
        if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end > session.end || start >= end) {
            return [skip, skip, skip, "Enter a start and end within the session, with the end later than the start."];
        }
        return [{key: session.key, range: [start, end]}, start, end, ""];
    },
};
