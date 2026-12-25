// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Course content, in the order of the book "Chess Step by Step".
// Every position and move here is checked offline (legality, checkmates,
// and engine checks that the expected moves are the right ones).

import type { Unit } from './types';

const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const EMPTY = '8/8/8/8/8/8/8/8 w - - 0 1';

export const COURSE: Unit[] = [
  // ---------------------------------------------------------------- 1
  {
    id: 'pieces',
    title: 'Meet the pieces',
    summary: 'The board, how every piece moves, and what each one is worth.',
    lessons: [
      {
        id: 'board',
        title: 'The board',
        steps: [
          {
            kind: 'read',
            text: 'A chessboard has 64 squares. The columns are called files and are named a to h from left to right. The rows are called ranks and are numbered 1 to 8 from White\'s side. Every square has a name: first its file, then its rank. The marked square is e4.',
            fen: EMPTY,
            marks: ['e4'],
          },
          { kind: 'tap', text: 'Tap the square e4.', fen: EMPTY, answer: ['e4'], check: { type: 'square' }, why: 'Find the file first (e), then go up to the rank (4).' },
          { kind: 'tap', text: 'Tap the square d5.', fen: EMPTY, answer: ['d5'], check: { type: 'square' }, why: 'File d, rank 5. The four squares d4, e4, d5 and e5 are the centre of the board.' },
          { kind: 'tap', text: 'Tap the square g7.', fen: EMPTY, answer: ['g7'], check: { type: 'square' }, why: 'File g is the second file from the right. Rank 7 is the second rank from Black\'s side.' },
          {
            kind: 'read',
            text: 'This is the starting position. The corner square on your right (h1) is always a light square. The queen starts on her own colour: the white queen on the light square d1, the black queen on the dark square d8.',
            fen: START,
          },
          { kind: 'tap', text: 'Tap the white queen.', fen: START, answer: ['d1'], check: { type: 'square' }, why: 'The white queen starts on d1, a light square, next to the king.' },
          { kind: 'tap', text: 'Tap the black king.', fen: START, answer: ['e8'], check: { type: 'square' }, why: 'The black king starts on e8, opposite the white king on e1.' },
        ],
      },
      {
        id: 'rook',
        title: 'The rook',
        steps: [
          {
            kind: 'read',
            text: 'The rook moves in straight lines: up, down, left or right, as many squares as it likes. It cannot jump over pieces. A rook is worth 5 points.',
            fen: '8/8/8/8/3R4/8/8/8 w - - 0 1',
            marks: ['d1', 'd2', 'd3', 'd5', 'd6', 'd7', 'd8', 'a4', 'b4', 'c4', 'e4', 'f4', 'g4', 'h4'],
          },
          { kind: 'collect', text: 'Capture all the stars with the rook. Try to use as few moves as you can.', piece: 'R', from: 'a1', targets: ['a6', 'f6', 'f2'], par: 3 },
          { kind: 'collect', text: 'The rook cannot jump over a star. Pick a good order.', piece: 'R', from: 'h1', targets: ['h5', 'h8', 'c5', 'c8'], par: 4 },
        ],
      },
      {
        id: 'bishop',
        title: 'The bishop',
        steps: [
          {
            kind: 'read',
            text: 'The bishop moves diagonally, as many squares as it likes. It always stays on squares of the same colour. A bishop is worth 3 points.',
            fen: '8/8/8/8/3B4/8/8/8 w - - 0 1',
            marks: ['a1', 'b2', 'c3', 'e5', 'f6', 'g7', 'h8', 'a7', 'b6', 'c5', 'e3', 'f2', 'g1'],
          },
          { kind: 'collect', text: 'Capture all the stars with the bishop.', piece: 'B', from: 'c1', targets: ['e3', 'g5', 'd8'], par: 3 },
          { kind: 'collect', text: 'This bishop lives on the light squares. Collect them all.', piece: 'B', from: 'f1', targets: ['b5', 'd7', 'h3', 'f5'], par: 4 },
        ],
      },
      {
        id: 'queen',
        title: 'The queen',
        steps: [
          {
            kind: 'read',
            text: 'The queen moves like a rook and a bishop together: any distance in a straight line or along a diagonal. She is the strongest piece, worth 9 points.',
            fen: '8/8/8/8/3Q4/8/8/8 w - - 0 1',
            marks: ['d1', 'd2', 'd3', 'd5', 'd6', 'd7', 'd8', 'a4', 'b4', 'c4', 'e4', 'f4', 'g4', 'h4', 'a1', 'b2', 'c3', 'e5', 'f6', 'g7', 'h8', 'a7', 'b6', 'c5', 'e3', 'f2', 'g1'],
          },
          { kind: 'collect', text: 'Capture all the stars with the queen.', piece: 'Q', from: 'd1', targets: ['d5', 'a8', 'h8', 'h2'], par: 4 },
          { kind: 'collect', text: 'One more. Look for moves that line up with the next star.', piece: 'Q', from: 'a1', targets: ['c3', 'c7', 'f4', 'h6', 'b2'], par: 5 },
        ],
      },
      {
        id: 'knight',
        title: 'The knight',
        steps: [
          {
            kind: 'read',
            text: 'The knight moves in an L shape: two squares in one direction and then one square to the side. It is the only piece that can jump over other pieces. A knight is worth 3 points.',
            fen: '8/8/8/8/3N4/8/8/8 w - - 0 1',
            marks: ['b3', 'b5', 'c2', 'c6', 'e2', 'e6', 'f3', 'f5'],
          },
          { kind: 'collect', text: 'Capture all the stars with the knight.', piece: 'N', from: 'b1', targets: ['c3', 'e4', 'f6'], par: 3 },
          { kind: 'collect', text: 'Knights need practice. Collect these.', piece: 'N', from: 'g1', targets: ['f3', 'd4', 'b5', 'a7'], par: 4 },
          { kind: 'collect', text: 'A tricky one: the knight needs extra hops to reach some squares.', piece: 'N', from: 'a1', targets: ['b3', 'd2', 'h1'], par: 5 },
        ],
      },
      {
        id: 'king-pawn',
        title: 'The king and the pawn',
        steps: [
          {
            kind: 'read',
            text: 'The king moves one square in any direction. He is the most important piece: if your king is trapped, you lose. A pawn moves straight forward one square, or two squares on its first move. It captures one square diagonally forward. It never moves backwards. A pawn is worth 1 point.',
          },
          { kind: 'collect', text: 'Walk the king to all the stars.', piece: 'K', from: 'e1', targets: ['e3', 'g4', 'f6'], par: 6 },
          { kind: 'collect', text: 'Pawns capture diagonally but move straight. Collect the stars with the pawn.', piece: 'P', from: 'e2', targets: ['d3', 'c4', 'b6'], par: 4 },
        ],
      },
      {
        id: 'values',
        title: 'What the pieces are worth',
        steps: [
          {
            kind: 'read',
            text: 'Points help you decide trades. Pawn 1, knight 3, bishop 3, rook 5, queen 9. The king has no points because he can never be traded. If you give a piece worth 3 and get back a piece worth 5, you win 2 points.',
          },
          {
            kind: 'choice',
            text: 'Which piece is worth more?',
            options: [
              { label: 'A rook', correct: true, why: 'A rook is worth 5 points, a bishop 3.' },
              { label: 'A bishop', why: 'A bishop is worth 3 points and a rook 5, so the rook is worth more.' },
            ],
          },
          {
            kind: 'choice',
            text: 'Your knight can take a rook, but then a pawn takes your knight. Is that a good trade for you?',
            options: [
              { label: 'Yes', correct: true, why: 'You give 3 points (knight) and get 5 points (rook). You win 2 points.' },
              { label: 'No', why: 'You give 3 points and get 5 points back, so you come out 2 points ahead.' },
            ],
          },
          {
            kind: 'choice',
            text: 'You can take a pawn with your queen, but then a knight takes your queen. Should you do it?',
            options: [
              { label: 'Yes', why: 'You would get 1 point and lose 9. Never give your queen for a pawn.' },
              { label: 'No', correct: true, why: 'You would get 1 point and lose 9. Always ask who can take back before you capture.' },
            ],
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 2
  {
    id: 'rules',
    title: 'Check, mate and special moves',
    summary: 'Check, checkmate, stalemate, castling, en passant and promotion.',
    lessons: [
      {
        id: 'check',
        title: 'Check',
        steps: [
          {
            kind: 'read',
            text: 'When a piece attacks the king, the king is in check. You must get out of check at once. There are three ways: move the king, put a piece in between, or capture the piece that gives check.',
            fen: '4r2k/8/8/8/8/8/3P4/4K3 w - - 0 1',
            arrows: [['e8', 'e1']],
          },
          {
            kind: 'move',
            text: 'Give check with your rook.',
            fen: '3k4/8/8/8/8/8/8/R5K1 w - - 0 1',
            line: ['Ra8+'],
            goal: 'check',
            hint: 'Put the rook on the same rank or file as the black king.',
            why: 'Your rook now attacks the king. That is check.',
          },
          {
            kind: 'move',
            text: 'Your king is in check from the black rook. Make any move that gets out of check.',
            fen: '4r2k/8/8/8/8/8/3P4/4K3 w - - 0 1',
            line: ['Kd1'],
            goal: 'any',
            why: 'Any legal move here gets you out of check. The board does not let you make a move that leaves your king in check.',
          },
          {
            kind: 'move',
            text: 'The black knight gives check. Capture it.',
            fen: '6k1/5ppp/8/8/8/5n2/5PPP/6K1 w - - 0 1',
            line: ['gxf3'],
            hint: 'Which of your pawns can capture diagonally onto f3?',
            why: 'Capturing the checking piece removes the check and wins a knight.',
            wrong: { Kh1: 'That escapes the check, but you can win the knight for free.', Kf1: 'That escapes the check, but you can win the knight for free.' },
          },
        ],
      },
      {
        id: 'mate',
        title: 'Checkmate and stalemate',
        steps: [
          {
            kind: 'read',
            text: 'Checkmate is check with no way out. That ends the game and the side that gives mate wins. Here the queen gives check and the white king protects her, so the black king cannot take her or run away.',
            fen: '6k1/6Q1/6K1/8/8/8/8/8 b - - 0 1',
          },
          {
            kind: 'move',
            text: 'Checkmate in one move.',
            fen: '6k1/5ppp/8/8/8/8/5PPP/1R4K1 w - - 0 1',
            line: ['Rb8#'],
            goal: 'mate',
            hint: 'The black king is stuck behind its own pawns.',
            why: 'The rook checks along the back rank and the king\'s own pawns block every escape. This is the back-rank mate.',
          },
          {
            kind: 'read',
            text: 'Stalemate is different: the side to move is not in check but has no legal move. Stalemate is a draw, even if one side has much more material. When you are winning, always check that your opponent still has a move.',
          },
          {
            kind: 'move',
            text: 'Checkmate in one move. Careful: one queen move gives stalemate.',
            fen: '7k/2Q5/6K1/8/8/8/8/8 w - - 0 1',
            line: ['Qc8#'],
            goal: 'mate',
            hint: 'Check the king along the back rank, or right next to him where your king protects the queen.',
            why: 'Checkmate. The queen gives check and the king has no square.',
            wrong: { Qf7: 'Stalemate! The black king is not in check and has no legal move, so the game is a draw.' },
          },
          {
            kind: 'choice',
            text: 'Black to move. Is this checkmate, stalemate, or neither?',
            fen: '7k/8/6Q1/8/8/8/5K2/8 b - - 1 1',
            options: [
              { label: 'Checkmate', why: 'The black king is not in check, so it cannot be checkmate.' },
              { label: 'Stalemate', correct: true, why: 'Black is not in check, but g8, g7 and h7 are all covered by the queen. No legal move means stalemate, a draw.' },
              { label: 'Neither', why: 'Look at every king move: g8, g7 and h7 are all covered by the queen, and Black has no other piece. That is stalemate.' },
            ],
          },
        ],
      },
      {
        id: 'castling',
        title: 'Castling',
        steps: [
          {
            kind: 'read',
            text: 'Castling moves two pieces at once. The king goes two squares toward a rook, and the rook jumps over to the other side of the king. You may castle only if the king and that rook have not moved, the squares between them are empty, and the king is not in check, does not pass through check, and does not land in check.',
            fen: 'r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R w KQkq - 1 5',
          },
          {
            kind: 'move',
            text: 'Castle kingside: move your king two squares to the right.',
            fen: 'r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R w KQkq - 1 5',
            line: ['O-O'],
            hint: 'Drag the king from e1 to g1. The rook comes along by itself.',
            why: 'Your king is now safe behind the pawns and your rook is ready to join the game.',
          },
          {
            kind: 'choice',
            text: 'Can White castle kingside here?',
            fen: 'r3k2r/8/8/8/2b5/8/8/R3K2R w KQkq - 0 1',
            arrows: [['c4', 'f1']],
            options: [
              { label: 'Yes', why: 'The bishop on c4 attacks f1. The king would pass through check, so castling kingside is not allowed.' },
              { label: 'No, the king would pass through check', correct: true, why: 'The bishop on c4 attacks f1, the square the king passes over. Castling queenside is still allowed.' },
              { label: 'No, the king has moved', why: 'Nothing has moved yet. The problem is the bishop on c4, which attacks f1.' },
            ],
          },
        ],
      },
      {
        id: 'special-pawn',
        title: 'En passant and promotion',
        steps: [
          {
            kind: 'read',
            text: 'En passant: when a pawn moves two squares and lands right beside your pawn, your pawn may capture it as if it had moved only one square. You must do it on the very next move, or the chance is gone.',
          },
          {
            kind: 'move',
            text: 'Black\'s pawn just moved two squares and landed beside yours. Capture it en passant.',
            fen: '4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1',
            pre: ['d5'],
            line: ['exd6'],
            hint: 'Your e5 pawn moves diagonally to d6, the square the black pawn passed over.',
            why: 'The black pawn is removed even though your pawn landed on d6. That is en passant.',
          },
          {
            kind: 'read',
            text: 'Promotion: a pawn that reaches the last rank turns into a queen, rook, bishop or knight. Almost always you choose a queen.',
          },
          {
            kind: 'move',
            text: 'Push your pawn to the last rank and make a queen.',
            fen: '4k3/1P6/8/8/8/8/8/4K3 w - - 0 1',
            line: ['b8=Q+'],
            hint: 'Move the pawn to b8 and pick the queen.',
            why: 'A new queen, and she even gives check.',
            wrong: { 'b8=R': 'A rook works too, but a queen is worth 9 points. Pick the queen.', 'b8=B': 'Pick the queen: she is worth 9 points, a bishop only 3.', 'b8=N': 'Pick the queen: she is worth 9 points, a knight only 3.' },
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 3
  {
    id: 'safety',
    title: 'Stop losing pieces',
    summary: 'The habit that wins the most games: never leave a piece hanging.',
    lessons: [
      {
        id: 'hanging',
        title: 'Free pieces',
        steps: [
          {
            kind: 'read',
            text: 'A piece is hanging when it can be captured and you cannot win back as much. At your level most games are not won by clever plans. They are lost by pieces left unprotected. So look for free pieces every move: yours and your opponent\'s.',
          },
          {
            kind: 'tap',
            text: 'One black piece can be taken for free. Tap it.',
            fen: '6k1/p4ppp/1p6/n7/3b4/2N5/5PPP/3R2K1 w - - 0 1',
            answer: ['d4'],
            check: { type: 'hanging', color: 'b' },
            hint: 'Look along your rook\'s file.',
            why: 'Your rook attacks the bishop on d4 and nothing defends it.',
          },
          {
            kind: 'move',
            text: 'Take it.',
            fen: '6k1/p4ppp/1p6/n7/3b4/2N5/5PPP/3R2K1 w - - 0 1',
            line: ['Rxd4'],
            why: 'A free bishop, 3 points up. Notice that the bishop was also attacking your knight on c3.',
          },
          {
            kind: 'tap',
            text: 'Black has left something big hanging. Tap it.',
            fen: 'r3k2r/ppp2ppp/2n5/3q4/3P4/2N5/PPP2PPP/R2QKB1R w KQkq - 0 1',
            answer: ['d5'],
            check: { type: 'hanging', color: 'b' },
            hint: 'Which black piece does your knight attack?',
            why: 'The queen on d5 is attacked by your knight and defended by nothing.',
          },
          {
            kind: 'move',
            text: 'Win the queen.',
            fen: 'r3k2r/ppp2ppp/2n5/3q4/3P4/2N5/PPP2PPP/R2QKB1R w KQkq - 0 1',
            line: ['Nxd5'],
            why: 'You win 9 points for nothing.',
          },
        ],
      },
      {
        id: 'counting',
        title: 'Count attackers and defenders',
        steps: [
          {
            kind: 'read',
            text: 'Is a piece safe? Count. Here the pawn on e5 is attacked twice (knight and pawn) and defended once (knight). Attacked more times than defended usually means it can be won. The real question is always: if we keep capturing on that square, who comes out ahead?',
            fen: 'r1bqkbnr/pppp1ppp/2n5/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R b KQkq - 0 3',
            arrows: [['f3', 'e5'], ['d4', 'e5'], ['c6', 'e5']],
          },
          {
            kind: 'choice',
            text: 'Should White play Nxe5 and take the pawn?',
            fen: 'rnbqkbnr/ppp2ppp/3p4/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3',
            arrows: [['f3', 'e5'], ['d6', 'e5']],
            options: [
              { label: 'Yes, it wins a pawn', why: 'The pawn on d6 defends e5. After Nxe5 dxe5 you gave a knight (3) for a pawn (1).' },
              { label: 'No, the d6 pawn takes back', correct: true, why: 'Attacked once, defended once. You would lose your knight for a pawn.' },
            ],
          },
          {
            kind: 'choice',
            text: 'Can White win the pawn on e5?',
            fen: '3r2k1/pp3ppp/2n5/4p3/8/5N1P/PP3PP1/4R1K1 w - - 0 1',
            options: [
              { label: 'Yes', correct: true, why: 'Your knight and rook attack e5 (two attackers). Only the knight on c6 defends it (one defender).' },
              { label: 'No', why: 'Count again: your knight and your rook both attack e5, and only the black knight defends it. Two against one.' },
            ],
          },
          {
            kind: 'move',
            text: 'Take the pawn on e5.',
            fen: '3r2k1/pp3ppp/2n5/4p3/8/5N1P/PP3PP1/4R1K1 w - - 0 1',
            line: ['Nxe5'],
            why: 'If Black takes back with Nxe5, your rook takes back with Rxe5. Two attackers beat one defender.',
          },
        ],
      },
      {
        id: 'save',
        title: 'Save your attacked piece',
        steps: [
          {
            kind: 'read',
            text: 'When your piece is attacked, you have a few choices: move it to a safe square, defend it, block the attack, or capture the attacker. First check that the new square is really safe.',
          },
          {
            kind: 'move',
            text: 'Black\'s pawn now attacks your knight. Move the knight to a safe square.',
            fen: '1nb3k1/ppp2ppp/8/8/3N4/8/PP3PPP/2B3K1 b - - 0 1',
            pre: ['c5'],
            line: ['Nf3'],
            alts: ['Nb3', 'Nb5', 'Nc2', 'Ne2'],
            hint: 'Avoid c6, e6 and f5: black pawns or the bishop guard them.',
            why: 'Your knight is safe. Before you move a piece, always check that no enemy pawn or piece guards the new square.',
            wrong: { Nc6: 'The pawn on b7 takes your knight.', Ne6: 'The pawn on f7 takes your knight.', Nf5: 'The bishop on c8 takes your knight.' },
          },
          {
            kind: 'choice',
            text: 'You want to play Ng5 to attack f7. Is it safe?',
            fen: 'r1bqkbnr/pppp1pp1/2n4p/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4',
            arrows: [['f3', 'g5']],
            options: [
              { label: 'Yes, it attacks f7', why: 'The pawn on h6 guards g5. After Ng5 hxg5 your knight is gone for nothing.' },
              { label: 'No, the h6 pawn takes it', correct: true, why: 'Right. Always ask: what guards the square I am moving to?' },
            ],
          },
        ],
      },
      {
        id: 'two-questions',
        title: 'The two questions',
        steps: [
          {
            kind: 'read',
            text: 'Ask two questions on every move. First: what does my opponent\'s last move attack? Second: after my move, is everything of mine still safe? These two questions alone will win you many games.',
          },
          {
            kind: 'tap',
            text: 'Black just moved the knight to c2. Tap every white piece it attacks.',
            fen: '6k1/ppp2pp1/7p/8/1n6/8/PP3PPP/R3Q1K1 b - - 0 1',
            pre: ['Nc2'],
            answer: ['a1', 'e1'],
            check: { type: 'attacks', from: 'c2' },
            hint: 'Trace the knight\'s L-shaped jumps from c2.',
            why: 'The knight attacks your rook on a1 and your queen on e1 at the same time.',
          },
          {
            kind: 'choice',
            text: 'One piece attacking two pieces at once is called...',
            options: [
              { label: 'A fork', correct: true, why: 'A fork. Knights are the best forking pieces because their jumps are hard to see.' },
              { label: 'A pin', why: 'A pin holds a piece in front of a more valuable one. Attacking two pieces at once is a fork.' },
              { label: 'Castling', why: 'Castling is a king move. Attacking two pieces at once is a fork.' },
            ],
          },
        ],
      },
      {
        id: 'back-rank',
        title: 'The back rank',
        steps: [
          {
            kind: 'read',
            text: 'A castled king behind three pawns has no way out if an enemy rook or queen reaches the first rank. Give your king an escape square (often with h3) before it is too late.',
            fen: '6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1',
            marks: ['h2'],
          },
          {
            kind: 'move',
            text: 'Punish Black\'s weak back rank. Checkmate in one.',
            fen: '3r2k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1',
            line: ['Rxd8#'],
            goal: 'mate',
            why: 'The black rook was the only guard of the back rank.',
          },
          {
            kind: 'choice',
            text: 'Black threatens Rd1, checkmate. What should White play?',
            fen: '3r2k1/5ppp/8/8/8/8/2R2PPP/6K1 w - - 0 1',
            arrows: [['d8', 'd1']],
            options: [
              { label: 'h3', correct: true, why: 'h3 gives your king the escape square h2. Now Rd1+ is not mate.' },
              { label: 'Rc7', why: 'Attacking f7 looks active, but Rd1 is checkmate. Defend first.' },
              { label: 'Rc8', why: 'Black simply takes your rook with Rxc8.' },
            ],
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 4
  {
    id: 'mates',
    title: 'Basic checkmates',
    summary: 'Mate a lone king with queen or rooks, and the patterns every player meets.',
    lessons: [
      {
        id: 'queen-mate',
        title: 'Queen and king against king',
        steps: [
          {
            kind: 'read',
            text: 'The method: use the queen to make the black king\'s box smaller, staying a knight\'s move away from the king. When the king is on the edge, bring your own king close and give mate. Watch out for stalemate: always leave the black king a move until you give mate.',
          },
          {
            kind: 'play',
            text: 'Checkmate the black king. He will try to run to the middle.',
            fen: '8/8/8/4k3/8/8/8/3QK3 w - - 0 1',
            maxMoves: 25,
            hint: 'Box the king in with the queen, then walk your king up to help.',
            why: 'You can mate with king and queen. Practise it until you can do it fast.',
          },
        ],
      },
      {
        id: 'rook-mate',
        title: 'Rook and king against king',
        steps: [
          {
            kind: 'read',
            text: 'The rook cuts the king off along a rank or file. Your own king walks up and stands opposite the black king. Then the rook gives check along the edge. When the black king walks away from your king, use a waiting move with the rook.',
          },
          {
            kind: 'play',
            text: 'Checkmate the black king. The rook already keeps him on the back rank.',
            fen: '3k4/1R6/2K5/8/8/8/8/8 w - - 0 1',
            maxMoves: 12,
            hint: 'Walk your king along with the black king, and check on the eighth rank when the kings face each other.',
            why: 'The rook covers the whole rank and your king covers the squares in front.',
          },
          {
            kind: 'play',
            text: 'A harder one: the king starts in the middle. Push him to an edge, then mate.',
            fen: '8/8/8/4k3/8/8/8/R3K3 w - - 0 1',
            maxMoves: 40,
            hint: 'Cut the king off with the rook, bring your king close, and shrink the box one line at a time.',
            why: 'This mate takes patience. Keep the rook far from the black king so he cannot attack it.',
          },
        ],
      },
      {
        id: 'ladder',
        title: 'The ladder mate',
        steps: [
          {
            kind: 'read',
            text: 'With two rooks you do not even need your king. One rook cuts off a rank, the other gives check on the next rank, and they climb like a ladder until the king reaches the edge.',
          },
          {
            kind: 'play',
            text: 'Checkmate the black king with your two rooks.',
            fen: '8/8/8/8/3k4/7R/8/K5R1 w - - 0 1',
            maxMoves: 12,
            hint: 'Check on the next rank with one rook while the other holds the rank behind. Keep the rooks far from the king.',
            why: 'The ladder: rank by rank, the king is pushed to the edge.',
          },
        ],
      },
      {
        id: 'patterns',
        title: 'Mating patterns',
        steps: [
          {
            kind: 'move',
            text: 'Checkmate in one. Rook and knight work together.',
            fen: '7k/R7/5N2/8/8/2K5/8/8 w - - 0 1',
            line: ['Rh7#'],
            goal: 'mate',
            why: 'The rook checks from h7, protected by the knight, which also covers g8. This is the Arabian mate.',
          },
          {
            kind: 'move',
            text: 'Checkmate in one.',
            fen: '8/4N1pk/8/3R4/8/8/5PPP/6K1 w - - 0 1',
            line: ['Rh5#'],
            goal: 'mate',
            why: 'The knight covers g6 and g8, and the rook mates along the h-file. This is Anastasia\'s mate.',
          },
          {
            kind: 'move',
            text: 'Checkmate in one.',
            fen: 'r5k1/5ppp/5P2/8/8/6Q1/6PP/6K1 w - - 0 1',
            line: ['Qxg7#'],
            goal: 'mate',
            why: 'The pawn on f6 protects the queen on g7. This pattern is called Lolli\'s mate.',
          },
          {
            kind: 'move',
            text: 'Checkmate in one with a bishop.',
            fen: '2kr4/p2n4/8/8/5B2/8/4B3/6K1 w - - 0 1',
            line: ['Ba6#'],
            goal: 'mate',
            why: 'Two bishops on crossing diagonals. The bishop on f4 covers b8 and c7. This is Boden\'s mate.',
          },
          {
            kind: 'move',
            text: 'Checkmate in one. The black rooks are in the way of their own king.',
            fen: '3rkr2/8/8/8/8/1Q6/8/6K1 w - - 0 1',
            line: ['Qe6#'],
            goal: 'mate',
            why: 'The rooks stand like shoulder pads and block the king. This is the epaulette mate.',
          },
          {
            kind: 'move',
            text: 'Checkmate in three. Use checks only.',
            fen: '5rk1/5Npp/8/8/2Q5/8/8/6K1 w - - 0 1',
            line: ['Nh6+', 'Kh8', 'Qg8+', 'Rxg8', 'Nf7#'],
            goal: 'mate',
            prompts: ['Start with a knight check.', 'Now sacrifice the queen next to the king.', 'Finish it.'],
            hint: 'Knight check first, then a queen sacrifice on g8.',
            why: 'The king is surrounded by its own pieces and the knight mates. This is the smothered mate, also called Philidor\'s Legacy.',
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 5
  {
    id: 'opening',
    title: 'The opening',
    summary: 'Opening principles, the Italian Game, and the traps you must know.',
    lessons: [
      {
        id: 'principles',
        title: 'Opening principles',
        steps: [
          {
            kind: 'read',
            text: 'Four rules carry you through any opening. 1. Fight for the centre with pawns and pieces. 2. Bring out your knights and bishops quickly. 3. Castle early. 4. Do not move the same piece twice or bring out your queen early without a good reason.',
            fen: START,
            marks: ['d4', 'e4', 'd5', 'e5'],
          },
          {
            kind: 'choice',
            text: 'Which first move fights for the centre?',
            fen: START,
            options: [
              { label: 'e4', correct: true, why: 'e4 puts a pawn in the centre and opens lines for the queen and a bishop.' },
              { label: 'h4', why: 'h4 does nothing for the centre and weakens your king\'s side.' },
              { label: 'a3', why: 'a3 is a wasted move: it does not fight for the centre or develop a piece.' },
            ],
          },
          {
            kind: 'move',
            text: 'After 1.e4 e5, bring out a knight toward the centre.',
            fen: 'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2',
            line: ['Nf3'],
            alts: ['Nc3'],
            hint: 'Knights belong on f3 and c3 in the opening.',
            why: 'A knight in the centre controls more squares. "Knight on the rim is dim": avoid a3 and h3.',
            wrong: { Nh3: 'Knights on the edge control few squares. Bring it toward the centre.', Na3: 'Knights on the edge control few squares. Bring it toward the centre.', Qh5: 'Bringing the queen out early lets Black develop with tempo by attacking her.' },
          },
          {
            kind: 'choice',
            text: 'White\'s bishop on c4 aims at one weak black square. Which one?',
            fen: 'r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3',
            arrows: [['c4', 'f7']],
            options: [
              { label: 'f7', correct: true, why: 'f7 is defended only by the king. Many early attacks and traps aim at f7 (and f2 for White).' },
              { label: 'd5', why: 'The bishop does cover d5, but the real target is f7, defended only by the black king.' },
              { label: 'b5', why: 'The bishop can go to b5, but its target is f7, defended only by the king.' },
            ],
          },
        ],
      },
      {
        id: 'italian',
        title: 'Play the Italian Game',
        steps: [
          {
            kind: 'read',
            text: 'The Italian Game is a great first opening for White. It follows every principle: centre pawn, knight out, bishop out aiming at f7, then castle. Play it move by move. The black replies come by themselves.',
          },
          {
            kind: 'move',
            text: 'Play the Italian Game.',
            fen: START,
            line: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'c3', 'Nf6', 'd4'],
            prompts: [
              'Put a pawn in the centre: play e4.',
              'Develop the knight and attack e5: play Nf3.',
              'Develop the bishop toward f7: play Bc4.',
              'Prepare a big centre with c3.',
              'Now strike in the centre with d4.',
            ],
            why: 'This is the Giuoco Piano. White has a strong centre and fast development.',
          },
          {
            kind: 'move',
            text: 'In this quieter Italian line, make your king safe.',
            fen: 'r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R w KQkq - 1 5',
            line: ['O-O'],
            hint: 'Castle kingside.',
            why: 'Castled king, rook on its way to the centre. Your opening is done the right way.',
          },
        ],
      },
      {
        id: 'traps',
        title: 'Opening traps',
        steps: [
          {
            kind: 'move',
            text: 'Black has left f7 weak. Checkmate in one. This is Scholar\'s Mate.',
            fen: 'r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4',
            line: ['Qxf7#'],
            goal: 'mate',
            why: 'The queen takes on f7, protected by the bishop. The king cannot take her.',
          },
          {
            kind: 'move',
            text: 'Now you are Black. White threatens Qxf7 mate. Stop it.',
            fen: 'r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3',
            line: ['g6'],
            alts: ['Qe7', 'Qf6', 'Nh6'],
            hint: 'Block the queen, or defend f7.',
            why: 'f7 is safe. If you play g6, next move you can attack the queen with Nf6.',
            wrong: { Nf6: 'Qxf7 is checkmate! The knight attacks the queen but does not stop the mate.', d6: 'Qxf7 is checkmate. Defend f7 or block the queen.' },
          },
          {
            kind: 'move',
            text: 'You are Black. White has weakened the diagonal to the king. Checkmate in one. This is Fool\'s Mate.',
            fen: 'rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2',
            line: ['Qh4#'],
            goal: 'mate',
            why: 'The diagonal from h4 to e1 is open. The fastest checkmate in chess.',
          },
          {
            kind: 'move',
            text: 'Black has just taken your queen. Do not take back! Checkmate in two. This is Légal\'s Mate.',
            fen: 'rn1qkbnr/ppp2p1p/3p2p1/4N3/2B1P3/2N5/PPPP1PPP/R1BbK2R w KQkq - 0 6',
            line: ['Bxf7+', 'Ke7', 'Nd5#'],
            goal: 'mate',
            prompts: ['Check with the bishop.', 'Mate with a knight.'],
            hint: 'Bishop takes on f7 with check, then a knight jumps in.',
            why: 'Three minor pieces checkmate the king. Your queen was a good price for that.',
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 6
  {
    id: 'tactics',
    title: 'Tactics',
    summary: 'Forks, pins, skewers, discovered attacks and removing the defender.',
    lessons: [
      {
        id: 'forks',
        title: 'Forks',
        steps: [
          {
            kind: 'read',
            text: 'A fork is one piece attacking two or more enemy pieces at once. Your opponent can only save one. To find knight forks, look at the enemy king, queen and rooks and ask: is there a safe square a knight\'s move from two of them?',
          },
          {
            kind: 'move',
            text: 'Win the rook with a knight fork.',
            fen: 'r3k3/pp3ppp/8/3N4/8/8/PPP2PPP/4K3 w - - 0 1',
            line: ['Nc7+', 'Kd7', 'Nxa8'],
            prompts: ['Fork the king and the rook.', 'Now take the rook.'],
            hint: 'Which square is a knight\'s move from both e8 and a8?',
            why: 'Nc7+ attacked the king and the rook. A check that also attacks a piece is very strong.',
          },
          {
            kind: 'move',
            text: 'Fork two black pieces with a pawn.',
            fen: '4k3/8/8/3n1b2/8/3PP3/8/4K3 w - - 0 1',
            line: ['e4'],
            hint: 'A pawn attacks the two squares diagonally in front of it.',
            why: 'e4 attacks the knight and the bishop, and d3 protects the pawn. One of them will fall.',
          },
          {
            kind: 'move',
            text: 'Win the rook with a queen fork.',
            fen: 'r5k1/6pp/8/7n/8/8/1b4PP/3Q2K1 w - - 0 1',
            line: ['Qd5+', 'Kf8', 'Qxa8+'],
            prompts: ['Check the king and attack the rook at the same time.', 'Take the rook.'],
            hint: 'Find a queen check that also lines up with a8.',
            why: 'Qd5+ checked the king along the diagonal and attacked the rook along the rank.',
          },
        ],
      },
      {
        id: 'pins',
        title: 'Pins and skewers',
        steps: [
          {
            kind: 'read',
            text: 'A pin: a piece cannot move because a more valuable piece (often the king) stands behind it. A skewer is the reverse: you attack the valuable piece, it moves away, and you take the piece behind it.',
          },
          {
            kind: 'move',
            text: 'The black knight is pinned to its king. Attack it with a pawn.',
            fen: '4k3/pp3ppp/3p4/4n3/8/5P2/PP4PP/4R1K1 w - - 0 1',
            line: ['f4'],
            hint: 'The knight cannot leave the e-file, because your rook would give check.',
            why: 'The knight cannot run away and you win it next move.',
          },
          {
            kind: 'move',
            text: 'Skewer the king and win the rook behind it.',
            fen: '8/8/8/8/r2k4/8/8/4K2R w - - 0 1',
            line: ['Rh4+', 'Kc5', 'Rxa4'],
            prompts: ['Check the king along the rank.', 'Take the rook.'],
            hint: 'Check along the fourth rank.',
            why: 'The king had to move out of the way and the rook behind it fell.',
          },
        ],
      },
      {
        id: 'discovered',
        title: 'Discovered attacks',
        steps: [
          {
            kind: 'read',
            text: 'A discovered attack happens when one piece moves out of the way and uncovers an attack by the piece behind it. If the moving piece also attacks something, you have two attacks at once.',
          },
          {
            kind: 'move',
            text: 'Move the bishop with check and uncover an attack on the queen.',
            fen: '3q2k1/5ppp/8/8/8/3B4/5PPP/3R2K1 w - - 0 1',
            line: ['Bxh7+', 'Kxh7', 'Rxd8'],
            prompts: ['Take on h7 with check.', 'Now your rook can take the queen.'],
            hint: 'The bishop blocks your rook\'s path to d8.',
            why: 'The bishop gave check and opened the d-file at the same time. A bishop for a queen.',
          },
          {
            kind: 'move',
            text: 'Take the queen with the knight. Your bishop gives check at the same time.',
            fen: '7k/pp5p/4q3/8/3N4/8/PB4PP/6K1 w - - 0 1',
            line: ['Nxe6+'],
            why: 'A discovered check: the knight moved away and the bishop on b2 now checks the king. Black cannot take back.',
          },
          {
            kind: 'move',
            text: 'Double check! Find checkmate in one.',
            fen: '3qkb1r/3p1ppp/8/8/4N3/8/8/4R1K1 w - - 0 1',
            line: ['Nd6#'],
            goal: 'mate',
            why: 'The knight and the rook both give check. Against a double check the king must move, and here he cannot.',
          },
        ],
      },
      {
        id: 'defenders',
        title: 'Remove the defender',
        steps: [
          {
            kind: 'read',
            text: 'Sometimes one enemy piece holds everything together. Capture it, chase it away, or lure it to another square, and the position falls apart.',
          },
          {
            kind: 'move',
            text: 'The knight on f6 defends h7. Remove it.',
            fen: 'q4rk1/5ppp/5n2/6BQ/8/3B4/5PPP/6K1 w - - 0 1',
            line: ['Bxf6'],
            hint: 'Your bishop on g5 can capture it.',
            why: 'The defender is gone. You threaten Qxh7 mate, and if Black takes back with gxf6, the black king is wide open.',
          },
          {
            kind: 'move',
            text: 'The black queen is the only guard of c8. Lure her away and mate. Mate in two.',
            fen: '6k1/1q3ppp/7r/8/8/4N2Q/5PPP/2R3K1 w - - 0 1',
            line: ['Qc8+', 'Qxc8', 'Rxc8#'],
            altLines: [['Rc8+', 'Qxc8', 'Qxc8#']],
            goal: 'mate',
            prompts: ['Give check on c8.', 'Mate on the back rank.'],
            hint: 'Check on c8. The black queen must take.',
            why: 'A deflection: the black queen was forced to capture, and the back rank fell.',
          },
          {
            kind: 'move',
            text: 'Mate in two. The rook on b8 is the last defender of the back rank.',
            fen: '1r4k1/5ppp/B7/7q/6Q1/8/5PPP/2R3K1 w - - 0 1',
            line: ['Qc8+', 'Rxc8', 'Rxc8#'],
            altLines: [['Rc8+', 'Rxc8', 'Qxc8#']],
            goal: 'mate',
            prompts: ['Deflect the rook.', 'Mate.'],
            hint: 'A queen check on c8.',
            why: 'The check on c8 pulled the rook away from the back rank, and the mate followed on the same square.',
          },
        ],
      },
      {
        id: 'tactics-practice',
        title: 'Tactics practice',
        steps: [
          {
            kind: 'move',
            text: 'White to play and win material.',
            fen: '4k3/1q3ppp/8/1N6/8/8/PPP2PPP/4K3 w - - 0 1',
            line: ['Nd6+', 'Kd7', 'Nxb7'],
            prompts: ['Find the fork.', 'Collect the queen.'],
            hint: 'A knight check that also hits the queen.',
            why: 'The knight forked king and queen.',
          },
          {
            kind: 'move',
            text: 'Mate in two.',
            fen: '1q4k1/3r1ppp/7R/8/8/3Q4/5PPP/4R1K1 w - - 0 1',
            line: ['Qxh7+', 'Kf8', 'Qh8#'],
            goal: 'mate',
            prompts: ['Start with a capture that gives check.', 'Mate.'],
            hint: 'The rook on h6 supports your queen on h7.',
            why: 'The rook on h6 protected the queen, and the king could only run to f8.',
          },
          {
            kind: 'move',
            text: 'Is anything loose? Win material.',
            fen: 'r3k2r/ppp2ppp/2n5/3q4/3P4/2N5/PPP2PPP/R2QKB1R w KQkq - 0 1',
            line: ['Nxd5'],
            why: 'The queen on d5 was not defended. Always scan for loose pieces first.',
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 7
  {
    id: 'thinking',
    title: 'Think before you move',
    summary: 'The thinking routine: see threats, and calculate with forcing moves.',
    lessons: [
      {
        id: 'routine',
        title: 'What does their move threaten?',
        steps: [
          {
            kind: 'read',
            text: 'The routine for every move. 1. What did my opponent\'s move change? What does it attack now? 2. What would they do if they could move twice? Look at their checks, captures and threats. 3. Only then look for your own move, checks and captures first. 4. Before you play it, check it is safe.',
          },
          {
            kind: 'tap',
            text: 'Black just played the queen to d6. Tap the square where Black wants to give checkmate.',
            fen: '1b4k1/5ppp/3q4/8/Q7/8/5PPP/1N3RK1 w - - 0 1',
            answer: ['h2'],
            check: { type: 'square' },
            arrows: [['b8', 'h2']],
            hint: 'Follow the diagonal from the bishop on b8 through the queen.',
            why: 'Queen and bishop line up on the diagonal to h2. Qxh2 would be mate.',
          },
          {
            kind: 'choice',
            text: 'How should White stop Qxh2 mate?',
            fen: '1b4k1/5ppp/3q4/8/Q7/8/5PPP/1N3RK1 w - - 0 1',
            options: [
              { label: 'h3', why: 'After h3 the queen still goes to h2 with mate. The "defence" does nothing.' },
              { label: 'g3', correct: true, why: 'g3 blocks the diagonal, so the bishop no longer supports the queen on h2. f4 also works.' },
              { label: 'Kh1', why: 'Qxh2 is still mate: the bishop protects the queen.' },
            ],
          },
          {
            kind: 'tap',
            text: 'Look at the black knight. Tap the square where it would attack your king and rook together.',
            fen: '4k3/8/8/8/1n6/8/PP3PPP/R3K3 w - - 0 1',
            answer: ['c2'],
            check: { type: 'square' },
            hint: 'From which square does a knight attack both e1 and a1?',
            why: 'Nc2+ would fork your king and your rook.',
          },
          {
            kind: 'choice',
            text: 'How do you stop the fork on c2?',
            fen: '4k3/8/8/8/1n6/8/PP3PPP/R3K3 w - - 0 1',
            options: [
              { label: 'Kd2', correct: true, why: 'The king leaves e1 and also guards c2. Kd1 or Kf1 also work.' },
              { label: 'a3', why: 'a3 attacks the knight, but Nc2+ comes first and wins your rook.' },
              { label: 'h3', why: 'h3 does nothing. Nc2+ forks your king and rook.' },
            ],
          },
        ],
      },
      {
        id: 'calculate',
        title: 'Calculate with forcing moves',
        steps: [
          {
            kind: 'read',
            text: 'To see far ahead, follow forcing moves: checks, captures and threats. After a check your opponent has only a few replies, so the tree of moves stays thin and you can see three, four, five moves deep.',
          },
          {
            kind: 'move',
            text: 'Mate in three. Count Black\'s replies after each check.',
            fen: '3r2k1/5ppp/8/q4R1Q/8/8/5PPP/1N4K1 w - - 0 1',
            line: ['Qxf7+', 'Kh8', 'Qf8+', 'Rxf8', 'Rxf8#'],
            goal: 'mate',
            prompts: ['Checks first. Your rook on f5 helps.', 'Black had only one reply. Check again, even if it costs the queen.', 'Mate.'],
            hint: 'Take on f7 with check.',
            why: 'Every move was a check and Black always had exactly one reply. That is why you could see it all.',
          },
          {
            kind: 'move',
            text: 'Mate in three. Use forcing moves.',
            fen: '3q2k1/1Q3rpp/1R3R2/8/8/8/5PPP/6K1 w - - 0 1',
            line: ['Qxf7+', 'Kh8', 'Qf8+', 'Qxf8', 'Rxf8#'],
            goal: 'mate',
            prompts: ['Capture with check.', 'Check again on f8.', 'Mate.'],
            hint: 'Your rook on f6 supports the queen on f7.',
            why: 'Two checks in a row left Black one reply each time.',
          },
        ],
      },
      {
        id: 'greedy',
        title: 'Look one move further',
        steps: [
          {
            kind: 'choice',
            text: 'Black just played Nd4. Should White take the pawn on e5?',
            fen: 'r1bqkbnr/pppp1ppp/8/4p3/2BnP3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4',
            options: [
              { label: 'Yes, Nxe5 wins a pawn', why: 'After Nxe5 Qg5 the queen attacks your knight and g2. You must find an exact move just to stay equal.' },
              { label: 'No, play Nxd4', correct: true, why: 'After Nxd4 exd4 you develop quickly and stay clearly better. When the opponent offers material, look one move further.' },
            ],
          },
          {
            kind: 'choice',
            text: 'You are Black. White\'s knight and bishop both attack f7. What should you play?',
            fen: 'r1bqkb1r/pppp1ppp/2n2n2/4p1N1/2B1P3/8/PPPP1PPP/RNBQK2R b KQkq - 5 4',
            flip: true,
            arrows: [['g5', 'f7'], ['c4', 'f7']],
            options: [
              { label: 'd5', correct: true, why: 'd5 blocks the bishop and attacks it. This is the main line.' },
              { label: 'Nxe4', why: 'It ignores the threat. After Bxf7+ your king is stuck in the centre.' },
              { label: 'h6', why: 'Too slow. Nxf7 forks your queen and rook.' },
            ],
          },
        ],
      },
    ],
  },

  // ---------------------------------------------------------------- 8
  {
    id: 'endgames',
    title: 'Endgames',
    summary: 'The active king, the square of the pawn, opposition and rook endings.',
    lessons: [
      {
        id: 'square',
        title: 'The square of the pawn',
        steps: [
          {
            kind: 'read',
            text: 'In the endgame the king becomes a fighter. To know if a king can catch a passed pawn, draw a square from the pawn to its promotion square. If the king can step into that square, it catches the pawn.',
            fen: '8/8/8/8/P4k2/8/8/7K w - - 0 1',
            marks: ['a4', 'b4', 'c4', 'd4', 'e4', 'e5', 'e6', 'e7', 'e8', 'a8', 'b8', 'c8', 'd8', 'a5', 'a6', 'a7'],
          },
          {
            kind: 'choice',
            text: 'White to move. Can the black king catch the a-pawn?',
            fen: '8/8/8/8/P4k2/8/8/7K w - - 0 1',
            options: [
              { label: 'Yes', why: 'After a5 the square shrinks to a5-d5-d8-a8. The king on f4 cannot step into it, so the pawn queens.' },
              { label: 'No', correct: true, why: 'After a5 the new square is a5-d5-d8-a8. The king on f4 is outside it and cannot catch the pawn.' },
            ],
          },
          {
            kind: 'move',
            text: 'Now it is Black to move. Step into the square and catch the pawn.',
            fen: '8/8/8/8/P4k2/8/8/7K b - - 0 1',
            line: ['Ke4'],
            alts: ['Ke5'],
            hint: 'The square runs from a4 to e4 and up to e8.',
            why: 'The king is inside the square, so it will catch the pawn.',
          },
        ],
      },
      {
        id: 'opposition',
        title: 'The opposition',
        steps: [
          {
            kind: 'read',
            text: 'When two kings stand face to face with one square between them, the side that does NOT have to move has the opposition. In king and pawn endings, getting in front of your pawn with the opposition is often the only way to win.',
            fen: '8/4k3/8/4K3/4P3/8/8/8 b - - 0 1',
          },
          {
            kind: 'move',
            text: 'White to move and win. Only one move does it.',
            fen: '8/8/8/4k3/8/8/3KP3/8 w - - 0 1',
            line: ['Ke3'],
            hint: 'Put your king face to face with the black king, in front of your pawn.',
            why: 'You took the opposition. The black king must give way and your king leads the pawn forward.',
            wrong: { Kd3: 'Now Black takes the opposition with Kd5 and it is a draw.', e4: 'Pushing the pawn early lets the black king block it. Use your king first.', e3: 'Pushing the pawn early lets the black king block it. Use your king first.' },
          },
          {
            kind: 'move',
            text: 'Again, White to move and win. Find the only winning move.',
            fen: '8/8/8/3k4/8/8/3KP3/8 w - - 0 1',
            line: ['Kd3'],
            hint: 'Face the black king.',
            why: 'Opposition again. The king in front of the pawn wins.',
            wrong: { Ke3: 'Black answers Ke5 and takes the opposition. Draw.', e4: 'Too early. Black blocks the pawn and it is a draw.' },
          },
          {
            kind: 'choice',
            text: 'White to move. Can White win this?',
            fen: '7k/8/6K1/7P/8/8/8/8 w - - 0 1',
            options: [
              { label: 'Yes', why: 'With a rook pawn the black king hides in the corner. It is always a draw.' },
              { label: 'No, it is a draw', correct: true, why: 'The black king cannot be driven out of the corner. A king in front of a rook pawn draws.' },
            ],
          },
        ],
      },
      {
        id: 'rook-endings',
        title: 'Rook endings',
        steps: [
          {
            kind: 'read',
            text: 'Rook endings are the most common endings. Two positions are worth knowing by heart. The Lucena position is how the stronger side wins. The Philidor position is how the weaker side draws.',
          },
          {
            kind: 'demo',
            text: 'The Lucena position. White wins by "building a bridge". Step through the moves.',
            fen: '1K6/1P1k4/8/8/8/8/r7/2R5 w - - 0 1',
            moves: ['Rd1+', 'Ke7', 'Rd4', 'Ra1', 'Kc7', 'Rc1+', 'Kb6', 'Rb1+', 'Kc6', 'Rc1+', 'Kb5', 'Rb1+', 'Rb4'],
            notes: [
              'First the rook checks the black king away from the pawn.',
              'The king steps aside.',
              'The key move: the rook goes to the fourth rank to build the bridge.',
              'Black waits for a chance to check.',
              'The white king comes out.',
              'Black starts checking.',
              'The king walks toward the rook.',
              'Another check.',
              'The king keeps coming.',
              'And another.',
              'The king reaches b5.',
              'One more check.',
              'The bridge! The rook blocks the check, the checks are over and the pawn will promote.',
            ],
          },
          {
            kind: 'read',
            text: 'The Philidor position: Black\'s rook stays on the sixth rank and keeps the white king out. Only when the white pawn steps to the sixth rank does the rook go to the back and check from behind. Then the white king has nowhere to hide.',
            fen: '4k3/7R/r7/3KP3/8/8/8/8 b - - 0 1',
          },
        ],
      },
    ],
  },
];
