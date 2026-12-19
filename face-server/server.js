
const express = require("express");
const http = require("http");
const socketIo = require("socket.io");
const cors = require("cors");

const app = express();
const server = http.createServer(app);

app.use(express.json());
app.use(cors());

app.use(express.static(__dirname));
app.get("/", (req, res) => res.sendFile(__dirname + "/face.html"));

const io = socketIo(server, {
  cors: {
    origin: "*",
    methods: ["GET", "POST"],
  },
});

io.on("connection", (socket) => {
  console.log("New client connected");
  socket.emit("change-expression", "reset");
  socket.on("disconnect", () => {
    console.log("Client disconnected");
  });
});

app.post("/express", (req, res) => {
  const requestData = req.body;
  const expression = requestData.expression;
  console.log("sending: ", expression);
  io.emit("change-expression", expression);
  res.send({ status: "expression changed" });
});

app.post("/exec-func", async (req, res) => {
  programData = req.body;
  console.log("executing: ", programData);
  io.emit("execute-expression", programData);
  res.send({ status: "completed" });
});

const PORT = 3001;
server.listen(PORT, () => {
  console.log(`Server running on port ${PORT}`);
});

