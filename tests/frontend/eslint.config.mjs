import ts from 'typescript-eslint'
export default [{files:['src/**/*.{ts,tsx}'],languageOptions:{parser:ts.parser},
 plugins:{'@typescript-eslint':ts.plugin},rules:{'@typescript-eslint/no-unused-vars':'error','no-debugger':'error'}}]
